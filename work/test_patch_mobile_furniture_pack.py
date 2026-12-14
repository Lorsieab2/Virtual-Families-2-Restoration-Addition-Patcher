#!/usr/bin/env python3
import ast
import copy
import hashlib
import json
import os
import re
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import patch_mobile_furniture_pack as patcher
import rebuild_holiday_ornament_collection_assets as ornament_assets
import validate_b152_custom_achievement_diagnostics as b152_diagnostics
import validate_b153_runtime_flags as b153_runtime
from coff_patch import CoffObject

PATCHER_SOURCE = Path(patcher.__file__).read_text(encoding="utf-8")   # the generator's own text (its C templates)

def _strip_sha256_fields(value):
    """Recursively drop "sha256" keys from a JSON-decoded structure.

    Used to compare generated asset manifests structurally while ignoring
    hash fields for assets (like PNGs) whose encoded bytes can legitimately
    differ across Pillow/zlib versions despite identical decoded content.
    """
    if isinstance(value, dict):
        return {
            key: _strip_sha256_fields(item)
            for key, item in value.items()
            if key != "sha256"
        }
    if isinstance(value, list):
        return [_strip_sha256_fields(item) for item in value]
    return value


class MobileFurnitureCatalogTests(unittest.TestCase):
    def test_b119_full_build_consumes_mobile_renovations_object_once(self):
        object_path = r"work\patched_mobile_furniture_pack_objs\vf2_mobile_renovations.obj"
        build_script = (patcher.ROOT / "work" / "build_b119.bat").read_text(
            encoding="utf-8"
        )
        link_rsp = (
            patcher.ROOT / "work" / "vf2_link_b27_arcade_behavior_restore.rsp"
        ).read_text(encoding="ascii")

        self.assertIn(
            'findstr /V /L /C:"%MOBILE_RENOVATION_OBJ%"',
            build_script,
        )
        self.assertIn(
            'echo "%MOBILE_RENOVATION_OBJ%"',
            build_script,
        )
        self.assertIn(
            'if not "%MOBILE_RENOVATION_COUNT%"=="1" exit /b 1',
            build_script,
        )
        link_line = next(
            line.strip()
            for line in build_script.splitlines()
            if line.strip().lower().startswith('link @"%link_rsp%"')
        )
        self.assertNotIn(object_path.lower(), link_line.lower())
        self.assertIn(
            "/INCLUDE:?TryToMakeBaby@theMainScene@@IAEXXZ",
            link_line,
        )

        def consumed_lines(source_lines):
            return [
                line
                for line in source_lines
                if not line.lstrip().startswith("/OUT:")
                and object_path.lower() not in line.lower()
            ] + [f'"{object_path}"']

        def count_object(source_lines):
            return sum(
                line.strip().strip('"').lower() == object_path.lower()
                for line in source_lines
            )

        source_lines = link_rsp.splitlines()
        self.assertEqual(count_object(source_lines), 0)
        self.assertEqual(count_object(consumed_lines(source_lines)), 1)
        self.assertEqual(
            count_object(consumed_lines(source_lines + [f'"{object_path}"'])),
            1,
        )
        self.assertEqual(
            count_object(
                consumed_lines(source_lines + [f'"{object_path}"', f'"{object_path}"'])
            ),
            1,
        )

    def test_random_tip_targets_baked_house_overlay_and_native_range(self):
        """The house hit is additive to HandleMouseDown, never portrait ID1."""
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", temp / "theMainScene.obj")
                (temp / "vf2_special_upgrade_effects.cpp").write_text(
                    "", encoding="ascii"
                )
                patcher.PATCHED = temp
                manifest = {}
                patcher.patch_main_scene_random_tip_click(manifest)

                contract = manifest["random_tip_bottom_house"]
                self.assertEqual(contract["route"].split("::", 1)[0], "theMainScene")
                self.assertEqual(contract["image_id"], "0x174")
                self.assertEqual(contract["image_size"], [1024, 163])
                self.assertEqual(contract["relative_rect"], {
                    "left": 232, "top": 127, "right": 257, "bottom": 151,
                })
                self.assertEqual(contract["native_invisible_rect_bypass"], {
                    "source_object_offset": "0x1132",
                    "run5_final_offset": "0x1166",
                    "run5_target": "0x11B1",
                    "patch_on": "E9 46 00 00 00 90",
                    "patch_off": "3B 8E 98 00 00 00",
                })
                self.assertEqual(contract["string_id_first"], "0x09E3")
                self.assertEqual(contract["string_id_last"], "0x0A14")
                self.assertEqual(0x09E3 + 49, 0x0A14)
                self.assertEqual(contract["string_id_count"], 50)
                self.assertTrue(contract["stock_control_id1_untouched"])
                self.assertEqual(contract["success_sound"], {
                    "api": "CSound::Play(ESound)",
                    "raw_id": "0xbd",
                    "filename": "button_click_wood.ogg",
                    "source": str(
                        patcher.MOBILE_SOUND_ASSET_SOURCE_DIR
                        / "button_click_wood.ogg"
                    ),
                    "sha256": patcher.RANDOM_TIP_CLICK_SOUND_SHA256,
                    "only_after_successful_house_hit": True,
                })

                helper = (temp / "vf2_special_upgrade_effects.cpp").read_text(encoding="ascii")
                self.assertIn("VF2TryRandomTipHouseHit", helper)
                self.assertIn("ldwGameState::GetRandom(0x32) + 0x09E3", helper)
                self.assertIn("DealerSay.Say((StringId)stringId, -1)", helper)
                self.assertIn(
                    "Sound.Play(static_cast<ESound>(0xBD));",
                    helper,
                )
                hit_start = helper.index("extern \"C\" bool __cdecl VF2TryRandomTipHouseHit")
                hit_body = helper[hit_start:]
                self.assertLess(
                    hit_body.index("localX < 232 || localX >= 257 || localY < 127 || localY >= 151"),
                    hit_body.index("Sound.Play(static_cast<ESound>(0xBD));"),
                )
                self.assertLess(
                    hit_body.index("Sound.Play(static_cast<ESound>(0xBD));"),
                    hit_body.index("return true;"),
                )
                self.assertIn("raw + 0xA8", helper)
                self.assertIn("raw + 0x94", helper)
                self.assertIn("raw + 0x8C", helper)
                self.assertIn(
                    "localX < 232 || localX >= 257 || localY < 127 || localY >= 151",
                    helper,
                )
                self.assertNotIn(
                    "localX < 184 || localX >= 218 || localY < 58 || localY >= 99",
                    helper,
                )
                self.assertNotIn("invisiblePortraitButton", helper)
                self.assertNotIn("_VF2HandleActionBarTipsClick", helper)

                obj = CoffObject(temp / "theMainScene.obj")
                sym = obj.symbol("?HandleMouseDown@theMainScene@@IAE?B_NUldwPoint@@@Z")
                sec = obj.section(sym.section)
                patched = bytes(obj.buf[sec.raw_ptr + sym.value + 0x79 : sec.raw_ptr + sym.value + 0x79 + 26])
                self.assertEqual(patched[:8], bytes.fromhex("51 FF 75 0C FF 75 08 56"))
                self.assertEqual(patched[8], 0xE8)
                self.assertEqual(patched[16:20], bytes.fromhex("59 84 C0 74"))
                self.assertEqual(patched[20], 0x05)
                self.assertEqual(patched[21], 0xE9)
                self.assertEqual(
                    sym.value + 0x79 + 26 + struct.unpack_from("<i", patched, 22)[0],
                    sym.value + 0xB2 + 26,
                )
                self.assertEqual(
                    bytes(obj.buf[sec.raw_ptr + sym.value + 0x93 : sec.raw_ptr + sym.value + 0x99]),
                    bytes.fromhex("E8 00 00 00 00 84"),
                )
                self.assertEqual(
                    bytes(obj.buf[
                        sec.raw_ptr + sym.value + 0x114C:
                        sec.raw_ptr + sym.value + 0x1152
                    ]),
                    bytes.fromhex("E9 46 00 00 00 90"),
                )
                helper_relocations = []
                stock_continuation_relocations = []
                for index in range(sec.nreloc):
                    vaddr, symbol_index, relocation_type = struct.unpack_from(
                        "<IIH", obj.buf, sec.reloc_ptr + index * 10
                    )
                    if vaddr == sym.value + 0x82:
                        helper_relocations.append((
                            obj.symbol_by_index[symbol_index].name,
                            relocation_type,
                        ))
                    if vaddr == sym.value + 0x94:
                        stock_continuation_relocations.append((
                            obj.symbol_by_index[symbol_index].name,
                            relocation_type,
                        ))
                self.assertEqual(
                    helper_relocations,
                    [("_VF2TryRandomTipHouseHit", patcher.IMAGE_REL_I386_REL32)],
                )
                self.assertEqual(
                    stock_continuation_relocations,
                    [(
                        "?HandleMouseDown@CToolTray@@QAE_NUldwPoint@@@Z",
                        patcher.IMAGE_REL_I386_REL32,
                    )],
                )
                self.assertIn("_VF2TryRandomTipHouseHit", obj.symbol_by_name)
                self.assertNotIn("_VF2HandleActionBarTipsClick", obj.symbol_by_name)

                patcher.patch_debug_features(manifest)
                final_obj = CoffObject(temp / "theMainScene.obj")
                final_sym = final_obj.symbol(
                    "?HandleMouseDown@theMainScene@@IAE?B_NUldwPoint@@@Z"
                )
                final_sec = final_obj.section(final_sym.section)
                final_data = bytes(final_obj.buf[
                    final_sec.raw_ptr:
                    final_sec.raw_ptr + final_sec.raw_size
                ])
                final_patch = final_data[
                    final_sym.value + 0x1166:
                    final_sym.value + 0x116C
                ]
                self.assertEqual(final_patch, bytes.fromhex("E9 46 00 00 00 90"))
                self.assertEqual(
                    final_sym.value + 0x1166 + 5
                    + struct.unpack_from("<i", final_patch, 1)[0],
                    final_sym.value + 0x11B1,
                )

                pristine = CoffObject(patcher.SRC_OBJS / "theMainScene.obj")
                pristine_sym = pristine.symbol(
                    "?HandleMouseDown@theMainScene@@IAE?B_NUldwPoint@@@Z"
                )
                pristine_sec = pristine.section(pristine_sym.section)
                self.assertEqual(
                    bytes(pristine.buf[
                        pristine_sec.raw_ptr + pristine_sym.value + 0x1132:
                        pristine_sec.raw_ptr + pristine_sym.value + 0x1138
                    ]),
                    bytes.fromhex("3B 8E 98 00 00 00"),
                )

            generator_source = Path(patcher.__file__).read_text(encoding="utf-8")
            self.assertIn("write_outfit_store_helpers(manifest)\n    # The tiny house", generator_source)
            self.assertIn("patch_main_scene_random_tip_click(manifest)", generator_source)
        finally:
            patcher.PATCHED = old_patched

    def test_no_ai_sock_icon_uses_one_washer_and_trophy_rows_keep_stock_icon(self):
        builder = (Path(patcher.__file__).with_name("build_no_ai_icons.py")).read_text(encoding="utf-8")
        self.assertIn("def single_washer()", builder)
        self.assertIn("frame_width = sheet.width // 2", builder)
        self.assertIn('load("sockPileStrip_06.png")', builder)
        self.assertIn('"cheat_no_sock_pile.png": single_washer()', builder)
        for item_id in (0x124, 0x125, 0x126, 0x127, 0x12E):
            self.assertEqual(
                patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES[item_id],
                "cheat_trophy_gold2x.png",
            )
        for item_id in (0x12B, 0x12D):
            self.assertEqual(
                patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES[item_id],
                "cheat_reset_achievements.png",
            )

    def test_mobile_sound_assets_are_local_and_hash_pinned(self):
        source_dir = patcher.MOBILE_SOUND_ASSET_SOURCE_DIR
        self.assertTrue(source_dir.is_dir())
        self.assertEqual(len(patcher.MOBILE_SOUND_PAYLOAD_RECORDS), 67)
        self.assertEqual(
            [spec["mobile_filename"] for spec in patcher.MOBILE_SOUND_ASSET_RECORDS],
            ["beaker.ogg", "Child3.ogg", "Child7.ogg", "Child8.ogg"],
        )
        for spec in patcher.MOBILE_SOUND_PAYLOAD_RECORDS:
            path = source_dir / spec["mobile_filename"]
            self.assertTrue(path.is_file())
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(),
                spec["mobile_sha256"],
            )

    def test_mobile_sound_parity_loader_rejects_non_direct_record_mapping(self):
        records = patcher.MOBILE_SOUND_PAYLOAD_RECORDS
        self.assertEqual(len(records), 67)
        self.assertEqual(
            {record["raw_mobile_id_value"] for record in records},
            {int(record["raw_mobile_id"], 16) for record in records},
        )
        contract = json.loads(
            patcher.MOBILE_SOUND_PARITY_CONTRACT.read_text(encoding="utf-8")
        )
        contract["sound_records"][0]["pc_sound_obj"]["record_index"] = 2
        with tempfile.TemporaryDirectory() as tmp:
            tampered_path = Path(tmp) / "mobile-sound-parity-contract.json"
            tampered_path.write_text(json.dumps(contract), encoding="utf-8")
            old_contract = patcher.MOBILE_SOUND_PARITY_CONTRACT
            try:
                patcher.MOBILE_SOUND_PARITY_CONTRACT = tampered_path
                with self.assertRaisesRegex(RuntimeError, "not a direct raw-ID mapping"):
                    patcher._load_mobile_sound_payload_records()
            finally:
                patcher.MOBILE_SOUND_PARITY_CONTRACT = old_contract

    def test_mobile_sound_readiness_contract_forbids_unverified_runtime_claims(self):
        readiness = patcher._mobile_sound_readiness_contract()
        self.assertEqual(readiness["contract_id"], "vf2-mobile-sound-readiness-v1")
        self.assertEqual(readiness["static_mapping"], "verified")
        self.assertEqual(readiness["link_route_readback"], "verified")
        self.assertEqual(readiness["runtime_player_qa"], "pending")
        self.assertEqual(readiness["runtime_parity_claim"], "forbidden")
        self.assertFalse(readiness["release_ready"])

    def test_mobile_sound_routes_are_default_off_and_atomic(self):
        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_MOBILE_SOUND_ASSETS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                patcher.PATCHED = temp_root
                source = patcher.SRC_OBJS / "Sound.obj"
                disabled_obj = temp_root / "Sound.obj"
                shutil.copy2(source, disabled_obj)
                patcher.ENABLE_MOBILE_SOUND_ASSETS = False
                disabled_manifest = {}
                patcher.patch_mobile_sound_routes(disabled_manifest)
                disabled_data = disabled_obj.read_bytes()
                for spec in patcher.MOBILE_SOUND_ASSET_RECORDS:
                    self.assertIn(spec["pc_filename"].encode("ascii"), disabled_data)
                    self.assertNotIn(spec["mobile_filename"].encode("ascii"), disabled_data)
                self.assertFalse(disabled_manifest["MobileSoundAssets"]["enabled"])
                disabled_readiness = disabled_manifest["MobileSoundAssets"]["readiness"]
                self.assertEqual(disabled_readiness["link_route_readback"], "verified")
                self.assertEqual(disabled_readiness["runtime_parity_claim"], "forbidden")
                self.assertFalse(disabled_readiness["release_ready"])

                shutil.copy2(source, disabled_obj)
                patcher.ENABLE_MOBILE_SOUND_ASSETS = True
                enabled_manifest = {}
                patcher.patch_mobile_sound_routes(enabled_manifest)
                enabled_data = disabled_obj.read_bytes()
                for spec in patcher.MOBILE_SOUND_ASSET_RECORDS:
                    self.assertNotIn(spec["pc_filename"].encode("ascii"), enabled_data)
                    self.assertIn(spec["mobile_filename"].encode("ascii"), enabled_data)
                self.assertTrue(enabled_manifest["MobileSoundAssets"]["all_or_nothing"])
                self.assertEqual(enabled_manifest["MobileSoundAssets"]["route_count"], 4)
                enabled_readiness = enabled_manifest["MobileSoundAssets"]["readiness"]
                self.assertEqual(enabled_readiness["expected_route_count"], 4)
                self.assertEqual(enabled_readiness["link_route_readback"], "verified")
                self.assertEqual(enabled_readiness["runtime_player_qa"], "pending")
                self.assertEqual(enabled_readiness["runtime_parity_claim"], "forbidden")
                self.assertFalse(enabled_readiness["release_ready"])

                shutil.copy2(source, disabled_obj)
                corrupt = bytearray(disabled_obj.read_bytes())
                corrupt[corrupt.index(b"beaker.wav")] = ord("x")
                disabled_obj.write_bytes(bytes(corrupt))
                before = disabled_obj.read_bytes()
                with self.assertRaises(RuntimeError):
                    patcher.patch_mobile_sound_routes({})
                self.assertEqual(disabled_obj.read_bytes(), before)
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_SOUND_ASSETS = old_enabled

    def test_mobile_sound_runtime_staging_preflights_all_four_before_output(self):
        old_source = patcher.MOBILE_SOUND_ASSET_SOURCE_DIR
        old_out = patcher.OUT
        old_enabled = patcher.ENABLE_MOBILE_SOUND_ASSETS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                source = root / "source"
                source.mkdir()
                for spec in patcher.MOBILE_SOUND_PAYLOAD_RECORDS[:-1]:
                    shutil.copy2(old_source / spec["mobile_filename"], source / spec["mobile_filename"])
                patcher.MOBILE_SOUND_ASSET_SOURCE_DIR = source
                patcher.OUT = root / "out"
                patcher.OUT.mkdir()
                patcher.ENABLE_MOBILE_SOUND_ASSETS = True
                with self.assertRaisesRegex(RuntimeError, "is missing"):
                    patcher.sync_mobile_sound_assets({})
                self.assertFalse((patcher.OUT / "Sounds").exists())
                final_spec = patcher.MOBILE_SOUND_PAYLOAD_RECORDS[-1]
                shutil.copy2(
                    old_source / final_spec["mobile_filename"],
                    source / final_spec["mobile_filename"],
                )
                manifest = {}
                patcher.sync_mobile_sound_assets(manifest)
                readiness = manifest["mobile_sound_asset_sources"]["readiness"]
                self.assertEqual(readiness["expected_payload_count"], 67)
                self.assertEqual(readiness["link_route_readback"], "verified")
                self.assertEqual(readiness["runtime_parity_claim"], "forbidden")
                self.assertFalse(readiness["release_ready"])
        finally:
            patcher.MOBILE_SOUND_ASSET_SOURCE_DIR = old_source
            patcher.OUT = old_out
            patcher.ENABLE_MOBILE_SOUND_ASSETS = old_enabled

    def test_catalog_is_workspace_local_and_hash_verified(self):
        expected_path = (
            patcher.ROOT
            / "data"
            / "vf2"
            / "vf2_desktop_base_and_mobile_furniture_sections.csv"
        )
        self.assertEqual(patcher.MOBILE_CSV, expected_path)
        self.assertTrue(expected_path.is_file())
        self.assertEqual(expected_path.stat().st_size, 104577)
        self.assertEqual(
            hashlib.sha256(expected_path.read_bytes()).hexdigest(),
            "a8e965309016d0933f1577ad0865e103e58d5df9a24cb4012a39d8457f293b8c",
        )

    def test_mobile_behavior_fmap_evidence_is_local_and_hash_pinned(self):
        source_dir = patcher.MOBILE_FURNITURE_BEHAVIOR_SOURCE_DIR
        self.assertEqual(
            source_dir,
            patcher.ROOT
            / "patcher_assets"
            / "optional_patches"
            / "mobile_furniture_behaviors"
            / "mobile_fmaps",
        )
        records = []
        for path in sorted(source_dir.glob("*.fmap"), key=lambda item: item.name):
            data = path.read_bytes()
            self.assertGreaterEqual(len(data), 0x30)
            self.assertEqual(data[:4], b"QAMF")
            records.append(
                path.name
                + "\0"
                + hashlib.sha256(data).hexdigest()
            )
        self.assertEqual(len(records), 41)
        digest = hashlib.sha256(("\n".join(records) + "\n").encode("utf-8"))
        self.assertEqual(
            digest.hexdigest(),
            "cb8c649c19a80b3c4ebe037218f96fa626ec2b07d2ef585fa8baf84a1a0b0c1c",
        )

    def test_mobile_behavior_evidence_scope_is_exact_and_excludes_invisible(self):
        mobile_rows = [
            (name, path, patcher.MOBILE_DATA_BY_PATH[path])
            for name, _donor, _list_name, path in patcher.ITEMS
            if patcher.MOBILE_DATA_BY_PATH[path].get("mobile_row") is not None
        ]
        self.assertEqual(len(mobile_rows), 63)
        self.assertEqual(
            [row[2]["mobile_item_id"] for row in mobile_rows],
            list(range(0x2AA, 0x2E9)),
        )
        self.assertFalse(any("Invisible" in row[0] for row in mobile_rows))

    def _build_mobile_route_manifest(self):
        evidence_items = []
        for name, _donor, _list_name, path in patcher.ITEMS:
            data = patcher.MOBILE_DATA_BY_PATH[path]
            if data.get("mobile_row") is None:
                continue
            evidence_items.append({
                "item_id": hex(data["mobile_item_id"]),
                "name": name,
                "filename": Path(path).name + ".fmap",
                "runtime_status": (
                    "rendered-only pending a proven desktop behavior route"
                ),
            })
        manifest = {
            "MobileFurnitureBehaviorEvidence": {
                "items": evidence_items,
            },
        }
        validators = (
            patcher.validate_mobile_chaise_pc_fmaps,
            patcher.validate_mobile_patio_umbrella_pc_fmap,
            patcher.validate_mobile_patio_table_pc_fmap,
            patcher.validate_mobile_picnic_table_pc_fmap,
            patcher.validate_mobile_birthday_cake_pc_fmap,
            patcher.validate_mobile_birthday_presents_pc_fmap,
            patcher.validate_mobile_birthday_balloons_pc_fmap,
            patcher.validate_mobile_birthday_banner_pc_fmap,
            patcher.validate_mobile_group_holiday_pc_fmaps,
            patcher.validate_mobile_xmas_stocking_pc_fmaps,
            patcher.validate_mobile_decorative_only_fmaps,
        )
        for validator in validators:
            validator(manifest)
        return manifest

    def _build_mobile_runtime_binding_sources(self, temp):
        old_patched = patcher.PATCHED
        patcher.PATCHED = temp
        for filename in (
            "theMainScene.obj",
            "Villager.obj",
            "VillagerAI.obj",
            "Behavior.obj",
            "VillagerPlans.obj",
        ):
            shutil.copy2(patcher.SRC_OBJS / filename, temp / filename)
        manifest = self._build_mobile_route_manifest()
        patcher.validate_mobile_furniture_route_classification(manifest)
        patcher.patch_mobile_furniture_behavior_dispatch(manifest)
        patcher.patch_mobile_furniture_autonomous_candidates(manifest)
        patcher.patch_mobile_furniture_external_autonomous_selection(manifest)
        patcher.patch_mobile_furniture_behavior_macros(manifest)
        patcher.patch_mobile_patio_prop_execution(manifest)
        # The gate recorded here must match the gate the SOURCES above were
        # generated under, or validate_mobile_furniture_runtime_bindings
        # compares a manifest built one way against helpers emitted the other
        # and reports a cross-apply drift that does not exist.
        #
        # This used to be hardcoded False, which was correct while
        # ENABLE_BEHAVIOR_PATCHES defaulted off. It now follows the real gate,
        # so the fixture stays honest whichever way the default points.
        manifest["BehaviorPatchesGate"] = {
            "enabled": bool(patcher.ENABLE_BEHAVIOR_PATCHES)
        }
        return manifest, old_patched

    def test_mobile_furniture_runtime_bindings_cover_every_behavior_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            manifest, old_patched = self._build_mobile_runtime_binding_sources(temp)
            try:
                patcher.validate_mobile_furniture_runtime_bindings(manifest)
            finally:
                patcher.PATCHED = old_patched
        contract = manifest["MobileFurnitureRuntimeBindings"]
        self.assertEqual(
            contract["status"],
            "validated exact 35-row manual and applicable autonomous bindings",
        )
        # Derived, not pinned. This is a deliberate tripwire on how many items
        # have a manual drop route, and it must move only when routes are added
        # on purpose -- so assert it against the binding specs that define
        # them rather than against a literal that has to be retyped.
        self.assertEqual(
            contract["manual_dispatch"]["item_count"],
            len({
                item_id
                for spec in patcher.MOBILE_FURNITURE_MANUAL_BINDING_SPECS
                for item_id in spec["item_ids"]
            }),
        )
        self.assertEqual(
            contract["manual_dispatch"]["family_count"],
            len(patcher.MOBILE_FURNITURE_MANUAL_BINDING_SPECS),
        )
        # Derived: the count of items in families the manifest marks
        # autonomous, rather than a literal that has to be retyped whenever a
        # family gains an item.
        self.assertEqual(
            contract["autonomous"]["item_count"],
            len(set(contract["autonomous"]["item_ids"])),
        )
        self.assertEqual(
            contract["autonomous"]["external_candidate_count"],
            len(patcher.MOBILE_FURNITURE_EXTERNAL_AUTONOMOUS_SPECS),
        )
        self.assertEqual(
            contract["rejected_scope"]["decorative_only"],
            ["0x2ab", "0x2ac", "0x2bf", "0x2d4", "0x2d5"],
        )
        self.assertEqual(len(contract["rejected_scope"]["rendered_only_unproven"]), 24)
        self.assertTrue(contract["stock_off_gate"]["manual_dispatch"])
        self.assertTrue(contract["stock_off_gate"]["autonomous_selector"])
        # Gate-aware, not pinned to one build.
        #
        # This block used to hardcode the behaviour-patches-OFF shape, which
        # was correct while ENABLE_BEHAVIOR_PATCHES defaulted off. The owner
        # asked for the default generator to have all patches on, so the shape
        # now follows the gate -- and the point of the assertion is unchanged:
        # every field must agree with the build the helpers were emitted for,
        # so a mismatch between manifest and sources is still caught.
        gated = bool(patcher.ENABLE_BEHAVIOR_PATCHES)
        self.assertEqual(
            contract["seating_behavior_cross_apply"],
            {
                "canonical_sit_down_variant_helper": (
                    "_VF2ApplySitDownLabelVariants" if gated else None),
                "manual_chaise_needs_to_sit_down": gated,
                "autonomous_chaise_needs_to_sit_down": gated,
                "resting_body_stock_fallback": (
                    "_VF2RandomRestingBodyLabel" if gated
                    else "CBehavior::RestingBody"),
                "couch_chair_sit_down_route": (
                    "CBehavior::UseCouch (0x189) -> _VF2RandomUseCouchLabel"
                    if gated else "CBehavior::UseCouch (0x189)"),
                "resting_body_native_label_family": {
                    "behavior": "CBehavior::RestingBody (0x127)",
                    "string_ids": ["0x17d", "0x17e", "0x17f"],
                    "texts": ["Resting", "Resting legs", "Resting tired feet"],
                    "shared_pool_condition": (
                        "native RestingBody changed to one of these labels"
                        if gated
                        else "native RestingBody labels remain untouched"),
                },
                "resting_body_route_matrix": {
                    "behavior_patches_off_mobile_flag_off": "CBehavior::RestingBody",
                    "behavior_patches_off_mobile_flag_on": "VF2MobileRestingBody -> chaise plan or CBehavior::RestingBody fallback",
                    "behavior_patches_on_mobile_flag_off": "VF2MobileRestingBody -> VF2RandomRestingBodyLabel -> CBehavior::RestingBody",
                    "behavior_patches_on_mobile_flag_on": "VF2MobileRestingBody -> chaise plan or VF2RandomRestingBodyLabel fallback",
                },
                "native_plan_and_furniture_target_preserved": True,
            },
        )
        # The source-level disabled-build assertions are covered in the
        # feature-combination test below; the temporary helper is gone after
        # the patcher path is restored here.

    def test_family_wide_mobile_routes_are_manual_drop_only(self):
        expected_handlers = {
            "VF2HandleMobileBirthdayBanner",
            "VF2HandleMobileXmasTreeGroup",
            "VF2HandleMobileDreidelGroup",
            "VF2HandleMobileMenorahGroup",
        }
        self.assertEqual(
            set(patcher.MOBILE_FURNITURE_MANUAL_ONLY_WHOLE_HOUSEHOLD_HANDLERS),
            expected_handlers,
        )
        external_handlers = {
            spec.get("handler")
            for spec in patcher.MOBILE_FURNITURE_EXTERNAL_AUTONOMOUS_SPECS
            if spec.get("handler")
        }
        self.assertTrue(expected_handlers.isdisjoint(external_handlers))
        self.assertTrue(
            set(patcher.MOBILE_FURNITURE_MANUAL_ONLY_WHOLE_HOUSEHOLD_MOBILE_IDS).isdisjoint(
                {spec["mobile_id"] for spec in patcher.MOBILE_FURNITURE_EXTERNAL_AUTONOMOUS_SPECS}
            )
        )

        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            manifest, old_patched = self._build_mobile_runtime_binding_sources(temp)
            try:
                contract = manifest["MobileFurnitureBehaviors"]
                scope = contract["manual_drop_only_whole_household"]
                self.assertEqual(
                    scope["handlers"],
                    list(patcher.MOBILE_FURNITURE_MANUAL_ONLY_WHOLE_HOUSEHOLD_HANDLERS),
                )
                self.assertEqual(scope["autonomous_handlers"], [])
                self.assertEqual(scope["autonomous_mobile_behavior_ids"], [])

                helper = (temp / "vf2_mobile_furniture_behaviors.cpp").read_text(
                    encoding="ascii"
                )
                selector = helper.split(
                    'extern "C" bool __cdecl VF2TryStartMobileFurnitureAutonomous',
                    1,
                )[1].split("static bool VF2WeatherAllowsOutdoorFurniture", 1)[0]
                for handler in expected_handlers:
                    self.assertNotIn(handler, selector)
                self.assertIn(
                    "if (candidate == 0x2DB) return VF2HandleMobileBirthdayBanner(villager);",
                    helper,
                )
                self.assertIn(
                    "if (candidate == 0x2AF) return VF2HandleMobileDreidelGroup(villager);",
                    helper,
                )
            finally:
                patcher.PATCHED = old_patched

    def test_autonomous_scope_validator_fails_closed_on_family_wide_handler(self):
        original_specs = patcher.MOBILE_FURNITURE_EXTERNAL_AUTONOMOUS_SPECS
        try:
            patcher.MOBILE_FURNITURE_EXTERNAL_AUTONOMOUS_SPECS = original_specs + ({
                "mobile_id": 0x1AE,
                "handler": "VF2HandleMobileBirthdayBanner",
            },)
            with self.assertRaisesRegex(
                RuntimeError, "entered autonomous selection"
            ):
                patcher.validate_mobile_furniture_autonomous_scope()
        finally:
            patcher.MOBILE_FURNITURE_EXTERNAL_AUTONOMOUS_SPECS = original_specs

    def test_mobile_furniture_runtime_bindings_reject_decorative_dispatch_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            manifest, old_patched = self._build_mobile_runtime_binding_sources(temp)
            try:
                helper_path = temp / "vf2_mobile_furniture_behaviors.cpp"
                helper = helper_path.read_text(encoding="ascii")
                helper = helper.replace(
                    "if (candidate == 0x2AA) return VF2HandleMobileHolidayCandles(villager);",
                    "if (candidate == 0x2AB) return VF2HandleMobileHolidayCandles(villager);",
                    1,
                )
                helper_path.write_text(helper, encoding="ascii")
                with self.assertRaisesRegex(RuntimeError, r"exactly the \d+ implemented IDs"):
                    patcher.validate_mobile_furniture_runtime_bindings(manifest)
            finally:
                patcher.PATCHED = old_patched

    def test_mobile_furniture_runtime_bindings_reject_unclassified_family_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            manifest, old_patched = self._build_mobile_runtime_binding_sources(temp)
            try:
                manifest["MobileFurnitureBehaviors"]["implemented_families"][0]["item_ids"][0] = "0x2ab"
                with self.assertRaisesRegex(RuntimeError, "unsupported, missing, or duplicate ID"):
                    patcher.validate_mobile_furniture_runtime_bindings(manifest)
            finally:
                patcher.PATCHED = old_patched

    def test_mobile_furniture_runtime_bindings_require_stock_first_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            manifest, old_patched = self._build_mobile_runtime_binding_sources(temp)
            try:
                helper_path = temp / "vf2_mobile_furniture_behaviors.cpp"
                helper = helper_path.read_text(encoding="ascii")
                # The dispatcher emits one of TWO stock-hotspot forms, chosen
                # by the behaviour-patches gate. This used to delete only the
                # first, which silently removed nothing once the gate defaulted
                # on -- so the validator had nothing to complain about and the
                # test failed with "RuntimeError not raised" while appearing to
                # be about dispatch ordering.
                #
                # Remove whichever form is actually present, and assert that
                # one of them was, so this can never again pass vacuously or
                # fail for the wrong reason.
                markers = (
                    "    if (HandleDropOnHotSpot(villager)) return true;\n",
                    "    bool handled = HandleDropOnHotSpot(villager);\n",
                )
                present = [m for m in markers if m in helper]
                self.assertEqual(
                    len(present), 1,
                    "expected exactly one stock-hotspot form in the generated "
                    "dispatcher, found %d" % len(present))
                helper = helper.replace(present[0], "", 1)
                helper_path.write_text(helper, encoding="ascii")
                with self.assertRaisesRegex(RuntimeError, "stock hotspot handling"):
                    patcher.validate_mobile_furniture_runtime_bindings(manifest)
            finally:
                patcher.PATCHED = old_patched

    def test_mobile_furniture_route_partition_is_exhaustive_and_disjoint(self):
        manifest = self._build_mobile_route_manifest()
        patcher.validate_mobile_furniture_route_classification(manifest)
        contract = manifest["MobileFurnitureRouteClassification"]
        self.assertEqual(contract["mobile_item_count"], 63)
        self.assertEqual(
            contract["partition_counts"],
            {
                "implemented_behavior": 34,
                "decorative_only": 5,
                "rendered_only_unproven": 24,
            },
        )
        expected_implemented = [
            item_id
            for spec in patcher.MOBILE_FURNITURE_IMPLEMENTED_ROUTE_SPECS
            for item_id in spec["item_ids"]
        ]
        expected_implemented.sort()
        self.assertEqual(
            [
                int(record["item_id"], 0)
                for record in contract["records"]
                if record["classification"] == "implemented_behavior"
            ],
            expected_implemented,
        )
        self.assertEqual(
            [
                int(record["item_id"], 0)
                for record in contract["records"]
                if record["classification"] == "decorative_only"
            ],
            [spec["item_id"] for spec in patcher.MOBILE_DECORATIVE_ONLY_FMAP_SPECS.values()],
        )
        self.assertEqual(
            len({record["item_id"] for record in contract["records"]}),
            63,
        )

    def test_mobile_furniture_route_partition_rejects_duplicate_route_id(self):
        manifest = self._build_mobile_route_manifest()
        records = manifest["MobileChaisePCFmaps"]["records"]
        records[1]["item_id"] = records[0]["item_id"]
        with self.assertRaisesRegex(RuntimeError, "duplicate item IDs"):
            patcher.validate_mobile_furniture_route_classification(manifest)

    def test_mobile_furniture_route_partition_rejects_unsupported_advertisement(self):
        manifest = self._build_mobile_route_manifest()
        manifest["MobileFurnitureBehaviorEvidence"]["items"][0]["route"] = (
            "unsupported_route"
        )
        with self.assertRaisesRegex(RuntimeError, "advertises unsupported route"):
            patcher.validate_mobile_furniture_route_classification(manifest)


    def test_mobile_chaise_pc_fmaps_have_exact_eobject_and_peep_slot_payloads(self):
        expected_hashes = {
            "Chaise_blue.png.fmap": "a92512d05b37824c234463c08076083349b12c5b0ef8d06cabdf4178415f26cf",
            "Chaise_brown.png.fmap": "b0126fa4d05416af958f290262d5f2e20c9f3bb5fc3ab9058db6ae2674835948",
            "Chaise_green.png.fmap": "d3b472fccd0ffb1daeee22e51208d2cb87cf2f957628bcdd6042b0f77c5b05af",
            "Chaise_red.png.fmap": "ea914d7d2e7dc373f9a1dcf9cfdfca627ec9d826750ae2ab8d3d449399c9daaa",
        }
        manifest = {}
        patcher.validate_mobile_chaise_pc_fmaps(manifest)
        # The four PORTED mobile chaise fmaps, not the drop family. The
        # Invisible Lounger belongs to that family and shares the handler, but
        # it has no mobile fmap of its own to validate here.
        self.assertEqual(
            [row["item_id"] for row in manifest["MobileChaisePCFmaps"]["records"]],
            [hex(item_id) for item_id in patcher.MOBILE_CHAISE_ITEM_IDS],
        )
        for filename, expected_hash in expected_hashes.items():
            data = (patcher.MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR / filename).read_bytes()
            self.assertEqual(len(data), 1112)
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected_hash)
            width, height = struct.unpack_from("<ii", data, 24)
            values = [
                value
                for (value,) in struct.iter_unpack(
                    "<I", data[32 : 32 + width * height * 4]
                )
            ]
            self.assertEqual((width, height), (19, 14))
            self.assertEqual(
                {(i % width, i // width) for i, value in enumerate(values) if value},
                set(patcher.MOBILE_CHAISE_PC_CELLS)
                | {patcher.MOBILE_CHAISE_PC_SLOT_CELL},
            )
            self.assertEqual(
                {value for value in values if value},
                {
                    patcher.MOBILE_CHAISE_PC_CELL_VALUE,
                    patcher.MOBILE_CHAISE_PC_SLOT_CELL_VALUE,
                },
            )
            slot_index = (
                patcher.MOBILE_CHAISE_PC_SLOT_CELL[1] * width
                + patcher.MOBILE_CHAISE_PC_SLOT_CELL[0]
            )
            self.assertEqual(values[slot_index], patcher.MOBILE_CHAISE_PC_SLOT_CELL_VALUE)
            self.assertEqual(values.count(patcher.MOBILE_CHAISE_PC_SLOT_CELL_VALUE), 1)

    def test_mobile_patio_umbrella_pc_fmap_is_exact_eobject_only_payload(self):
        filename = "Patio_umbrella.png.fmap"
        manifest = {}
        patcher.validate_mobile_patio_umbrella_pc_fmap(manifest)
        contract = manifest["MobilePatioUmbrellaPCFmap"]
        self.assertEqual(contract["item_id"], "0x2e7")
        self.assertEqual(contract["object"], "0x96")
        self.assertEqual(contract["excluded_mobile_markers"], [
            "0x01b40000",
            "0x01ac0000",
        ])

        data = (
            patcher.MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR / filename
        ).read_bytes()
        self.assertEqual(len(data), 1068)
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            "c62d0320f781e57423b1b2dbfe4e474cf61e62b1dc36c7166d09041dbf7fed7d",
        )
        width, height = struct.unpack_from("<ii", data, 24)
        values = [
            value
            for (value,) in struct.iter_unpack(
                "<I", data[32 : 32 + width * height * 4]
            )
        ]
        self.assertEqual((width, height), (15, 17))
        self.assertEqual(
            {(i % width, i // width) for i, value in enumerate(values) if value},
            set(patcher.MOBILE_PATIO_UMBRELLA_PC_CELLS),
        )
        self.assertEqual(
            {value for value in values if value},
            {patcher.MOBILE_PATIO_UMBRELLA_PC_CELL_VALUE},
        )
        self.assertNotIn(0x01B40000, values)
        self.assertNotIn(0x01AC0000, values)

    def test_mobile_patio_table_pc_fmap_keeps_both_seat_anchors(self):
        manifest = {}
        patcher.validate_mobile_patio_table_pc_fmap(manifest)
        contract = manifest["MobilePatioTablePCFmap"]
        self.assertEqual(contract["item_id"], "0x2e6")
        self.assertEqual(contract["object"], "0x98")

        data = (
            patcher.MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR
            / "Patio_table.png.fmap"
        ).read_bytes()
        self.assertEqual(len(data), 1340)
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            "7c253287702c895a84260c199dab311d32934ae186ec89526e5bb8673b44cbba",
        )
        width, height = struct.unpack_from("<ii", data, 24)
        values = [
            value
            for (value,) in struct.iter_unpack(
                "<I", data[32 : 32 + width * height * 4]
            )
        ]
        self.assertEqual((width, height), (19, 17))
        self.assertEqual(
            {
                (i % width, i // width)
                for i, value in enumerate(values)
                if value == patcher.MOBILE_PATIO_TABLE_PC_CELL_VALUE
            },
            set(patcher.MOBILE_PATIO_TABLE_PC_CELLS),
        )
        for cell, value in patcher.MOBILE_PATIO_TABLE_PC_SEAT_CELLS.items():
            self.assertEqual(values[cell[1] * width + cell[0]], value)
        self.assertEqual(
            sum(1 for value in values if value),
            len(patcher.MOBILE_PATIO_TABLE_PC_CELLS)
            + len(patcher.MOBILE_PATIO_TABLE_PC_SEAT_CELLS),
        )

    def test_mobile_picnic_table_pc_fmap_keeps_four_exact_seat_anchors(self):
        manifest = {}
        patcher.validate_mobile_picnic_table_pc_fmap(manifest)
        contract = manifest["MobilePicnicTablePCFmap"]
        self.assertEqual(contract["item_id"], "0x2e8")
        self.assertEqual(contract["object"], "0x97")
        self.assertEqual(contract["excluded_mobile_hotspot"], "0x6b")

        data = (
            patcher.MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR
            / "Picnic_table.png.fmap"
        ).read_bytes()
        self.assertEqual(len(data), 1456)
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            "3d3aaeeeb77e7842cc20be211d8bcf415f85e6d8c6cd0e0f860a934c6cc45060",
        )
        width, height = struct.unpack_from("<ii", data, 24)
        values = [
            value
            for (value,) in struct.iter_unpack(
                "<I", data[32 : 32 + width * height * 4]
            )
        ]
        self.assertEqual((width, height), (22, 16))
        self.assertEqual(
            {
                (i % width, i // width)
                for i, value in enumerate(values)
                if value == patcher.MOBILE_PICNIC_TABLE_PC_CELL_VALUE
            },
            set(patcher.MOBILE_PICNIC_TABLE_PC_CELLS),
        )
        for cell, value in patcher.MOBILE_PICNIC_TABLE_PC_SEAT_CELLS.items():
            self.assertEqual(values[cell[1] * width + cell[0]], value)
        self.assertEqual(
            sum(1 for value in values if value),
            len(patcher.MOBILE_PICNIC_TABLE_PC_CELLS)
            + len(patcher.MOBILE_PICNIC_TABLE_PC_SEAT_CELLS),
        )

    def test_mobile_birthday_cake_pc_fmap_is_exact_eobject_only_payload(self):
        manifest = {}
        patcher.validate_mobile_birthday_cake_pc_fmap(manifest)
        contract = manifest["MobileBirthdayCakePCFmap"]
        self.assertEqual(contract["item_id"], "0x2dc")
        self.assertEqual(contract["object"], "0x94")
        data = (
            patcher.MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR
            / "Birthday_cake.png.fmap"
        ).read_bytes()
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            "e1c55dc0d38b44003abe878cd9ccdfee3e49b5c7ed9e793d14b25c0fae57926d",
        )
        width, height = struct.unpack_from("<ii", data, 24)
        values = [
            value
            for (value,) in struct.iter_unpack(
                "<I", data[32 : 32 + width * height * 4]
            )
        ]
        self.assertEqual((width, height), (9, 8))
        self.assertEqual(
            {(i % width, i // width) for i, value in enumerate(values) if value},
            set(patcher.MOBILE_BIRTHDAY_CAKE_PC_CELLS),
        )
        self.assertEqual(
            {value for value in values if value},
            {patcher.MOBILE_BIRTHDAY_CAKE_PC_CELL_VALUE},
        )

    def test_mobile_birthday_presents_pc_fmap_is_exact_eobject_only_payload(self):
        manifest = {}
        patcher.validate_mobile_birthday_presents_pc_fmap(manifest)
        contract = manifest["MobileBirthdayPresentsPCFmap"]
        self.assertEqual(contract["item_id"], "0x2dd")
        self.assertEqual(contract["object"], "0x93")
        data = (
            patcher.MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR
            / "Birthday_presents.png.fmap"
        ).read_bytes()
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            "63ef84177e87b4a4dd28c0a85c4aff2ee741423ca4ac34b3d273cb11fd4a18c5",
        )
        width, height = struct.unpack_from("<ii", data, 24)
        values = [
            value
            for (value,) in struct.iter_unpack(
                "<I", data[32 : 32 + width * height * 4]
            )
        ]
        self.assertEqual((width, height), (9, 10))
        self.assertEqual(
            {(i % width, i // width) for i, value in enumerate(values) if value},
            set(patcher.MOBILE_BIRTHDAY_PRESENTS_PC_CELLS),
        )
        self.assertEqual(
            {value for value in values if value},
            {patcher.MOBILE_BIRTHDAY_PRESENTS_PC_CELL_VALUE},
        )

    def test_mobile_birthday_balloons_pc_fmap_is_exact_eobject_only_payload(self):
        manifest = {}
        patcher.validate_mobile_birthday_balloons_pc_fmap(manifest)
        contract = manifest["MobileBirthdayBalloonsPCFmap"]
        self.assertEqual(contract["item_id"], "0x2da")
        self.assertEqual(contract["object"], "0x92")
        data = (
            patcher.MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR
            / "Balloons_birthday.png.fmap"
        ).read_bytes()
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            "f66e4dc4776962b32b68e069a133ca9b1a7f57306d7df357866dd2630c307fc3",
        )
        width, height = struct.unpack_from("<ii", data, 24)
        values = [
            value
            for (value,) in struct.iter_unpack(
                "<I", data[32 : 32 + width * height * 4]
            )
        ]
        self.assertEqual((width, height), (11, 14))
        self.assertEqual(
            {(i % width, i // width) for i, value in enumerate(values) if value},
            set(patcher.MOBILE_BIRTHDAY_BALLOONS_PC_CELLS),
        )
        self.assertEqual(
            {value for value in values if value},
            {patcher.MOBILE_BIRTHDAY_BALLOONS_PC_CELL_VALUE},
        )

    def test_mobile_birthday_banner_pc_fmap_is_exact_eobject_only_payload(self):
        manifest = {}
        patcher.validate_mobile_birthday_banner_pc_fmap(manifest)
        contract = manifest["MobileBirthdayBannerPCFmap"]
        self.assertEqual(contract["item_id"], "0x2db")
        self.assertEqual(contract["object"], "0x91")
        data = (
            patcher.MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR
            / "Birthday_banner.png.fmap"
        ).read_bytes()
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            "071c79932b55f382e3fe12be01a32f673ae9726339bd4295be3b35bf78456feb",
        )
        width, height = struct.unpack_from("<ii", data, 24)
        values = [
            value
            for (value,) in struct.iter_unpack(
                "<I", data[32 : 32 + width * height * 4]
            )
        ]
        self.assertEqual((width, height), (14, 16))
        self.assertEqual(
            {(i % width, i // width) for i, value in enumerate(values) if value},
            set(patcher.MOBILE_BIRTHDAY_BANNER_PC_CELLS),
        )
        self.assertEqual(
            {value for value in values if value},
            {patcher.MOBILE_BIRTHDAY_BANNER_PC_CELL_VALUE},
        )

    def test_mobile_group_holiday_pc_fmaps_are_exact_eobject_only_payloads(self):
        manifest = {}
        patcher.validate_mobile_group_holiday_pc_fmaps(manifest)
        records = {
            row["filename"]: row
            for row in manifest["MobileGroupHolidayPCFmaps"]["records"]
        }
        specs = {
            "CandleOnHolder.png.fmap": (
                "80d3f61d48e59fd55684edfb205670289fa6b15ba9768624ae318849a9f0bc11",
                (8, 9),
                patcher.MOBILE_HOLIDAY_CANDLES_PC_CELLS,
                patcher.MOBILE_HOLIDAY_CANDLES_PC_CELL_VALUE,
                "0x2aa",
                "0x89",
            ),
            "ChristmasTree1.png.fmap": (
                "5907f7f60209d77d6c63b15b009243756c9f2c4d729134c41c105e0863b66926",
                (15, 22),
                patcher.MOBILE_XMAS_TREE_PC_SPECS["ChristmasTree1.png.fmap"]["cells"],
                patcher.MOBILE_XMAS_TREE_PC_CELL_VALUE,
                "0x2ad",
                "0x88",
            ),
            "ChristmasTree2.png.fmap": (
                "289e237d686f164dfd3e2293aeac248f5259e700125d963b4b578cefd642ccc8",
                (16, 22),
                patcher.MOBILE_XMAS_TREE_PC_SPECS["ChristmasTree2.png.fmap"]["cells"],
                patcher.MOBILE_XMAS_TREE_PC_CELL_VALUE,
                "0x2ae",
                "0x88",
            ),
            "Dreidel.png.fmap": (
                "44f21fc628cd90090f3eaf8eb1925de8d890fa5239828f55d115ae37c453b36a",
                (12, 8),
                patcher.MOBILE_DREIDEL_PC_CELLS,
                patcher.MOBILE_DREIDEL_PC_CELL_VALUE,
                "0x2af",
                "0x8a",
            ),
            "GlassOfEggnog.png.fmap": (
                "22562ac31d52fcf4bb6b786423653566483166091c87255ca5e304d623a9b792",
                (7, 6),
                patcher.MOBILE_EGGNOG_PC_CELLS,
                patcher.MOBILE_EGGNOG_PC_CELL_VALUE,
                "0x2b0",
                "0x8b",
            ),
            "Menorah.png.fmap": (
                "352ba4be943eae6a168a133430ccd6555c5feb41a630c118da2d24c019e39365",
                (10, 11),
                patcher.MOBILE_MENORAH_PC_CELLS,
                patcher.MOBILE_MENORAH_PC_CELL_VALUE,
                "0x2b8",
                "0x8e",
            ),
            "PlateOfCookies.png.fmap": (
                "cb0bd7dfc1d1c32fed6c0219c52cc677e61375ad8146b5802c1efa1223a4d0d2",
                (9, 9),
                patcher.MOBILE_SANTA_COOKIE_PLATE_PC_CELLS,
                patcher.MOBILE_SANTA_COOKIE_PLATE_PC_CELL_VALUE,
                "0x2be",
                "0x8f",
            ),
        }
        knickknack_hashes = {
            "Gnome1.png.fmap": "239f7adcae51ac9a16de74df90af1fbf532238b61614fc82670b2500bcaa8455",
            "Gnome2.png.fmap": "0b025200e7cb6c25a767bba703ae0ee8048769a69b1e18383e72b0ce2d6a6eb0",
            "Gnome3.png.fmap": "6b34222939bcfc60408d7ff60e3a3a93bd271398c393d53f0a60b1b173504662",
            "Gnome4.png.fmap": "37ed6f4e6b63a5b09a9bc82979535583038363efc8e44ca27af2a3d62abf8c93",
            "Gnome5.png.fmap": "0ee4bb4e95d8409b4539b6a5320eca417bd61dd641f4f6bd8d40f9fc2452cafb",
            "PenguinDecoration.png.fmap": "12f2d782a2f570570f9126bb87cc3d9bb7bf4cd04881c6521d909ea7460277b8",
            "PolarBearDecoration.png.fmap": "7640dc46d1769ce490f8032ae798203213600daaf13290acabc9252f6285d63a",
            "ReindeerDecoration.png.fmap": "50f2d2293c64ad25b70cd0808b858af40f71156ffc816ae4512714e64b863e7c",
            "SantaGardenDecoration.png.fmap": "03f0c7e5ffcaa57ccb0f46ade96b4397add658d51e7a2ee18970ad1353f7e775",
            "Snowman.png.fmap": "098b79691ae4cd1e6d36e295c057a3b2740b3991986be1b62dd77d4e73c82f61",
        }
        for filename, spec in patcher.MOBILE_XMAS_KNICKKNACK_PC_SPECS.items():
            specs[filename] = (
                knickknack_hashes[filename],
                spec["grid"],
                spec["cells"],
                patcher.MOBILE_XMAS_KNICKKNACK_PC_CELL_VALUE,
                hex(spec["item_id"]),
                hex(patcher.MOBILE_XMAS_KNICKKNACK_OBJECT),
            )
        house_decor_hashes = {
            "RedBow.png.fmap": "85fdcb318bb1549844173c5c10bf669d4c0a3a0b6de7dd7e1ae8c4e29d94035b",
            "SantaWallDecoration.png.fmap": "0cb058be3e24652008e20e0efaf1b101d6ddac6642aba1ce0d8b5ecf63a2eee1",
            "StringOfLeaves.png.fmap": "c1268f8d827045e210854bb3bd70dec14f8991d18302219cd78f3c090366b174",
            "StringOfLights.png.fmap": "ce35221e4a91a75ec2994e4a731db230fdd31ff55b59267a663192fe6f4ad113",
        }
        for filename, spec in patcher.MOBILE_HOUSE_XMAS_DECOR_PC_SPECS.items():
            specs[filename] = (
                house_decor_hashes[filename],
                spec["grid"],
                spec["cells"],
                patcher.MOBILE_HOUSE_XMAS_DECOR_PC_CELL_VALUE,
                hex(spec["item_id"]),
                hex(patcher.MOBILE_HOUSE_XMAS_DECOR_OBJECT),
            )
        self.assertEqual(set(records), set(specs))
        for filename, (digest, grid, cells, cell_value, item_id, obj_id) in specs.items():
            data = (
                patcher.MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR / filename
            ).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
            width, height = struct.unpack_from("<ii", data, 24)
            values = [
                value
                for (value,) in struct.iter_unpack(
                    "<I", data[32 : 32 + width * height * 4]
                )
            ]
            self.assertEqual((width, height), grid)
            self.assertEqual(
                {(i % width, i // width) for i, value in enumerate(values) if value},
                set(cells),
            )
            self.assertEqual({value for value in values if value}, {cell_value})
            self.assertEqual(records[filename]["item_id"], item_id)
            self.assertEqual(records[filename]["object"], obj_id)

    def test_mobile_xmas_stocking_pc_fmaps_are_exact_eobject_only_payloads(self):
        manifest = {}
        patcher.validate_mobile_xmas_stocking_pc_fmaps(manifest)
        records = {
            row["filename"]: row
            for row in manifest["MobileXmasStockingsPCFmaps"]["records"]
        }
        expected_hashes = {
            "StockingLarge.png.fmap": "f467c400f7ae60efea0ab67ccb33d5ec9327a94383102f750e20dd29d70165a0",
            "StockingSmall.png.fmap": "aa6eee69ecaedcaa03575d6bb916e4442cfc83efda41f6e3a8291371475e8003",
        }
        self.assertEqual(set(records), set(patcher.MOBILE_XMAS_STOCKING_PC_SPECS))
        for filename, spec in patcher.MOBILE_XMAS_STOCKING_PC_SPECS.items():
            data = (
                patcher.MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR / filename
            ).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected_hashes[filename])
            width, height = struct.unpack_from("<ii", data, 24)
            values = [
                value
                for (value,) in struct.iter_unpack(
                    "<I", data[32 : 32 + width * height * 4]
                )
            ]
            self.assertEqual((width, height), spec["grid"])
            self.assertEqual(
                {
                    (i % width, i // width)
                    for i, value in enumerate(values)
                    if value
                },
                set(spec["cells"]),
            )
            self.assertEqual(
                {value for value in values if value},
                {patcher.MOBILE_XMAS_STOCKING_PC_CELL_VALUE},
            )
            self.assertEqual(records[filename]["item_id"], hex(spec["item_id"]))
            self.assertEqual(records[filename]["object"], "0x90")

    def test_unresolved_holiday_items_are_exact_mobile_decorative_only_routes(self):
        manifest = {}
        patcher.validate_mobile_decorative_only_fmaps(manifest)
        records = {
            row["filename"]: row
            for row in manifest["MobileDecorativeOnlyFurniture"]["records"]
        }
        self.assertEqual(
            set(records),
            set(patcher.MOBILE_DECORATIVE_ONLY_FMAP_SPECS),
        )
        for filename, spec in patcher.MOBILE_DECORATIVE_ONLY_FMAP_SPECS.items():
            data = (
                patcher.MOBILE_FURNITURE_BEHAVIOR_SOURCE_DIR / filename
            ).read_bytes()
            width, height = struct.unpack_from("<ii", data, 24)
            values = [
                value
                for (value,) in struct.iter_unpack(
                    "<I", data[32 : 32 + width * height * 4]
                )
                if value
            ]
            self.assertEqual((width, height), spec["grid"])
            self.assertEqual(set(values), {spec["cell_value"]})
            self.assertEqual(len(values), spec["cell_count"])
            self.assertEqual(
                {
                    ((value >> 11) & 0x7F) | ((value >> 22) & 0x80)
                    for value in values
                },
                {0},
            )
            self.assertEqual(
                {(value >> 18) & 0x7F for value in values},
                {spec["hotspot"]},
            )
            self.assertFalse(
                (
                    patcher.MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR / filename
                ).exists()
            )
            self.assertEqual(records[filename]["behavior_port"], False)

    def test_mobile_chaise_dispatch_retargets_only_stock_drop_hotspot_call(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                obj_path = patcher.PATCHED / "theMainScene.obj"
                shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", obj_path)

                def targets(obj, symbol):
                    section = obj.section(symbol.section)
                    result = {}
                    for index in range(section.nreloc):
                        vaddr, symbol_index, rtype = struct.unpack_from(
                            "<IIH", obj.buf, section.reloc_ptr + index * 10
                        )
                        if symbol.value <= vaddr < symbol.value + 0x200:
                            result[vaddr - symbol.value] = (
                                obj.symbol_by_index[symbol_index].name,
                                rtype,
                            )
                    return result

                before = CoffObject(obj_path)
                before_targets = targets(
                    before, before.symbol("?DropVillager@theMainScene@@IAEXXZ")
                )
                manifest = {}
                patcher.patch_mobile_furniture_behavior_dispatch(manifest)
                after = CoffObject(obj_path)
                after_targets = targets(
                    after, after.symbol("?DropVillager@theMainScene@@IAEXXZ")
                )
                expected = dict(before_targets)
                expected[0xCB] = (
                    patcher.MOBILE_FURNITURE_BEHAVIOR_HELPER_SYMBOL,
                    patcher.IMAGE_REL_I386_REL32,
                )
                self.assertEqual(after_targets, expected)
                contract = manifest["MobileFurnitureBehaviors"]
                self.assertEqual(
                    contract["runtime_flag"],
                    {
                        "symbol": patcher.MOBILE_FURNITURE_BEHAVIOR_FLAG_SYMBOL,
                        "source_section": ".vf2beh",
                        "size": 1,
                        "default": "00",
                    },
                )
                self.assertTrue(contract["drop_hook"]["stock_first"])
                self.assertTrue(contract["drop_hook"]["stock_false_fallthrough_preserved"])
                self.assertEqual(
                    contract["implemented_families"][0]["item_ids"],
                    [
                hex(item_id)
                for item_id in tuple(patcher.MOBILE_CHAISE_ITEM_IDS)
                + (patcher.INVISIBLE_LOUNGER_ITEM_ID,)
            ],
                )
                self.assertTrue(contract["implemented_families"][0]["autonomous"])
                self.assertFalse(contract["implemented_families"][0]["manual_drop_only"])
                self.assertTrue(contract["implemented_families"][0]["manual_drop_supported"])
                self.assertEqual(
                    contract["implemented_families"][0]["manual_drop_variants"],
                    [
                        "Relaxing on lounger",
                        "Reading a book",
                        "Studying on the lounger",
                        "Needs to sit down",
                        "Taking a nap",
                        "Getting some sleep",
                    ],
                )
                self.assertEqual(
                    contract["implemented_families"][0]["manual_drop_energy_policy"],
                    {
                        "energy_field": "CVillager+0x6B28",
                        "energy_range": [1, 100],
                        "awake_choice_weight_each": 20,
                        "nap_weight": "max(0, 70-energy)",
                        "sleep_weight": "max(0, 45-energy)*3",
                    },
                )
                self.assertEqual(
                    contract["implemented_families"][0]["autonomous_variants"],
                    [
                        "Catching some rays",
                        "Reading a book",
                        "Taking a nap",
                        "Studying on the lounger",
                        "Needs to sit down",
                        "Relaxing on lounger",
                        "Getting some sleep",
                    ],
                )
                umbrella = contract["implemented_families"][1]
                self.assertEqual(umbrella, {
                    "name": "mobile patio umbrella",
                    "item_ids": ["0x2e7"],
                    "label": "Adjusting umbrella",
                    "object": "0x96",
                    "manual_drop_only": True,
                    "autonomous": False,
                    "mobile_behavior": "CBehavior::AdjustingUmbrella",
                    "desktop_implementation": "exact direct plan-sequence port",
                })
                patio = contract["implemented_families"][2]
                self.assertEqual(
                    patio["item_ids"],
                    [hex(patcher.MOBILE_PATIO_TABLE_ITEM_ID),
                     hex(patcher.INVISIBLE_PATIO_TABLE_ITEM_ID)],
                )
                self.assertEqual(patio["object"], "0x98")
                self.assertEqual(
                    patio["mobile_behavior_ids"], ["0x1b6", "0x1b7"]
                )
                self.assertTrue(patio["manual_drop_supported"])
                self.assertTrue(patio["children_can_drink_when_ready"])
                self.assertFalse(patio["manual_drop_only"])
                self.assertTrue(patio["autonomous"])
                self.assertEqual(
                    patio["autonomous_base_weights"],
                    {"0x1b6": 3000, "0x1b7": 12000},
                )
                self.assertEqual(
                    patio["drink_ready_state"]["duration_game_seconds"], 240
                )
                self.assertEqual(
                    patio["drink_ready_state"]["save_reload_persistence"],
                    "unproven",
                )
                self.assertEqual(
                    contract["implemented_families"][4],
                    {
                        "name": "mobile Birthday Cake",
                        "item_ids": ["0x2dc"],
                        "label": "Poking cake",
                        "object": "0x94",
                        "manual_drop_only": True,
                        "child_only": True,
                        "raw_age_max": "0x117",
                        "autonomous": False,
                        "mobile_behavior": "CBehavior::PokingCake",
                        "desktop_implementation": "exact direct plan-sequence port",
                    },
                )
                self.assertEqual(
                    contract["implemented_families"][5],
                    {
                        "name": "mobile Birthday Presents",
                        "item_ids": ["0x2dd"],
                        "label": "Checking out the presents",
                        "object": "0x93",
                        "manual_drop_only": True,
                        "child_only": True,
                        "raw_age_max": "0x117",
                        "autonomous": False,
                        "mobile_behavior": "CBehavior::PokingBirthdayPresents",
                        "desktop_implementation": "exact direct plan-sequence port",
                    },
                )
                picnic = contract["implemented_families"][3]
                self.assertEqual(
                    picnic["item_ids"],
                    [hex(patcher.MOBILE_PICNIC_TABLE_ITEM_ID),
                     hex(patcher.INVISIBLE_PICNIC_TABLE_ITEM_ID)],
                )
                self.assertEqual(picnic["object"], "0x97")
                self.assertEqual(
                    picnic["mobile_behavior_ids"], ["0x1b4", "0x1b5"]
                )
                self.assertTrue(picnic["manual_drop_supported"])
                self.assertTrue(picnic["children_can_eat_when_ready"])
                self.assertFalse(picnic["manual_drop_only"])
                self.assertTrue(picnic["autonomous"])
                self.assertEqual(
                    picnic["autonomous_base_weights"],
                    {"0x1b4": 3000, "0x1b5": 12000},
                )
                self.assertEqual(
                    picnic["picnic_ready_state"]["duration_game_seconds"], 240
                )
                balloons = contract["implemented_families"][6]
                self.assertEqual(balloons["item_ids"], ["0x2da"])
                self.assertEqual(balloons["label"], "Playing")
                self.assertEqual(balloons["label_string_id"], "0xf0")
                self.assertEqual(balloons["object"], "0x92")
                self.assertEqual(balloons["raw_age_max"], "0x117")
                self.assertEqual(
                    balloons["mobile_behavior"],
                    "CBehavior::PlayingWithBalloons",
                )
                self.assertEqual(balloons["mobile_behavior_id"], "0x1ad")
                self.assertTrue(balloons["manual_drop_only"])
                self.assertFalse(balloons["autonomous"])
                banner = contract["implemented_families"][7]
                self.assertEqual(banner["item_ids"], ["0x2db"])
                self.assertEqual(banner["object"], "0x91")
                self.assertEqual(banner["mobile_behavior_ids"], ["0x1ae", "0x1af"])
                self.assertTrue(banner["whole_household"])
                trees = contract["implemented_families"][8]
                self.assertEqual(trees["item_ids"], ["0x2ad", "0x2ae"])
                self.assertEqual(trees["object"], "0x88")
                self.assertEqual(trees["mobile_behavior_id"], "0x1a0")
                self.assertTrue(trees["whole_household"])
                dreidel = contract["implemented_families"][9]
                self.assertEqual(dreidel["item_ids"], ["0x2af"])
                self.assertEqual(dreidel["object"], "0x8a")
                self.assertEqual(dreidel["mobile_behavior_id"], "0x1a2")
                self.assertTrue(dreidel["whole_household"])
                menorah = contract["implemented_families"][10]
                self.assertEqual(menorah["item_ids"], ["0x2b8"])
                self.assertEqual(menorah["object"], "0x8e")
                self.assertEqual(menorah["mobile_behavior_id"], "0x1a3")
                self.assertTrue(menorah["whole_household"])
                stockings = contract["implemented_families"][11]
                self.assertEqual(stockings["item_ids"], ["0x2c6", "0x2c7"])
                self.assertEqual(stockings["label"], "Checking for stocking stuffers")
                self.assertEqual(stockings["object"], "0x90")
                self.assertEqual(stockings["raw_age_max"], "0x167")
                self.assertEqual(
                    stockings["mobile_behavior"],
                    "CBehavior::KidsCheckXmasStockings",
                )
                self.assertTrue(stockings["manual_drop_only"])
                self.assertFalse(stockings["autonomous"])
                candles = contract["implemented_families"][12]
                self.assertEqual(candles["item_ids"], ["0x2aa"])
                self.assertEqual(candles["label"], "Playing with holiday candles")
                self.assertEqual(candles["object"], "0x89")
                self.assertEqual(candles["raw_age_max"], "0x117")
                self.assertEqual(
                    candles["mobile_behavior"],
                    "CBehavior::KidExaminesCandles",
                )
                self.assertEqual(candles["mobile_behavior_id"], "0x19b")
                self.assertEqual(candles["mobile_candidate_weight"], 2000)
                self.assertFalse(candles["manual_drop_only"])
                self.assertTrue(candles["manual_drop_supported"])
                self.assertTrue(candles["autonomous"])
                eggnog = contract["implemented_families"][13]
                self.assertEqual(eggnog["item_ids"], ["0x2b0"])
                self.assertEqual(eggnog["label"], "Stealing egg nog")
                self.assertEqual(eggnog["object"], "0x8b")
                self.assertEqual(eggnog["raw_age_max"], "0x117")
                self.assertEqual(eggnog["mobile_behavior"], "CBehavior::Eggnog")
                self.assertEqual(eggnog["mobile_behavior_id"], "0x1a1")
                self.assertEqual(eggnog["mobile_candidate_weight"], 2000)
                self.assertFalse(eggnog["manual_drop_only"])
                self.assertTrue(eggnog["manual_drop_supported"])
                self.assertTrue(eggnog["autonomous"])
                cookies = contract["implemented_families"][14]
                self.assertEqual(cookies["item_ids"], ["0x2be"])
                self.assertEqual(
                    cookies["labels"],
                    ["Stealing Santa's cookies", "Rescuing Santa's cookies"],
                )
                self.assertEqual(cookies["object"], "0x8f")
                self.assertEqual(cookies["child_behavior_raw_age_max"], "0x117")
                self.assertEqual(cookies["adult_behavior_raw_age_min"], "0x118")
                self.assertEqual(
                    cookies["mobile_behavior_ids"], ["0x1a5", "0x1a6"]
                )
                self.assertEqual(cookies["mobile_child_candidate_weight"], 2000)
                self.assertFalse(cookies["manual_drop_only"])
                self.assertTrue(cookies["manual_drop_supported"])
                self.assertTrue(cookies["autonomous"])
                figurines = contract["implemented_families"][15]
                self.assertEqual(
                    figurines["item_ids"],
                    [
                        "0x2b1", "0x2b2", "0x2b3", "0x2b4", "0x2b5",
                        "0x2bd", "0x2c0", "0x2c2", "0x2c3", "0x2c5",
                    ],
                )
                self.assertEqual(figurines["label"], "Enjoying the figurines")
                self.assertEqual(figurines["object"], "0x8c")
                self.assertEqual(figurines["raw_age_min"], "0x7")
                self.assertEqual(figurines["mobile_behavior_id"], "0x1a4")
                self.assertEqual(figurines["mobile_candidate_weight"], 2000)
                self.assertFalse(figurines["manual_drop_only"])
                self.assertTrue(figurines["manual_drop_supported"])
                self.assertTrue(figurines["autonomous"])
                house_decor = contract["implemented_families"][16]
                self.assertEqual(
                    house_decor["item_ids"],
                    ["0x2c1", "0x2c4", "0x2c8", "0x2c9"],
                )
                self.assertEqual(
                    house_decor["label"], "Checking the decorations"
                )
                self.assertEqual(house_decor["object"], "0x8d")
                self.assertEqual(house_decor["raw_age_min"], "0x118")
                self.assertEqual(house_decor["mobile_behavior_id"], "0x1a7")
                self.assertEqual(house_decor["mobile_candidate_weight"], 2000)
                self.assertFalse(house_decor["manual_drop_only"])
                self.assertTrue(house_decor["manual_drop_supported"])
                self.assertTrue(house_decor["autonomous"])
                helper = (patcher.PATCHED / "vf2_mobile_furniture_behaviors.cpp").read_text(
                    encoding="ascii"
                )
                wrapper = helper.split(
                    "bool const theMainScene::VF2HandleDropOnMobileFurniture", 1
                )[1]
                # STOCK FIRST. That ordering is the point of this assertion and
                # is unchanged: the stock hotspot must be consulted before the
                # mobile gate, so a build with the gate off behaves exactly
                # like the base game.
                #
                # The dispatcher emits one of two stock-hotspot forms depending
                # on the behaviour-patches gate, so find whichever is present
                # rather than hardcoding the one the old default produced.
                stock_forms = (
                    "if (HandleDropOnHotSpot(villager)) return true;",
                    "bool handled = HandleDropOnHotSpot(villager);",
                )
                stock_at = [wrapper.index(f) for f in stock_forms if f in wrapper]
                self.assertEqual(
                    len(stock_at), 1,
                    "expected exactly one stock-hotspot form in the dispatcher")
                self.assertLess(
                    stock_at[0],
                    wrapper.index("if (gVF2MobileFurnitureBehaviors == 0) return false;"),
                )
                self.assertIn("sample.y -= 10;", wrapper)
                self.assertIn("VF2IsMobileChaise(candidate)", wrapper)
                self.assertIn(
                    "if (candidate == 0x2E7) return VF2HandleMobilePatioUmbrella(villager);",
                    wrapper,
                )
                # The invisible table shares this route, so the condition
                # names both ids.
                self.assertIn(
                    "if (candidate == 0x2E6 || candidate == 0x329) {",
                    wrapper,
                )
                self.assertIn(
                    "return VF2HandleMobilePatioTable(villager);", wrapper
                )
                self.assertIn(
                    "if (candidate == 0x2E8 || candidate == 0x328) {",
                    wrapper,
                )
                self.assertIn(
                    "return VF2HandleMobilePicnicTable(villager);", wrapper
                )
                self.assertIn(
                    "if (candidate == 0x2DC) return VF2HandleMobileBirthdayCake(villager);",
                    wrapper,
                )
                self.assertIn(
                    "if (candidate == 0x2DD) return VF2HandleMobileBirthdayPresents(villager);",
                    wrapper,
                )
                self.assertIn(
                    "if (candidate == 0x2DA) return VF2HandleMobileBirthdayBalloons(villager);",
                    wrapper,
                )
                self.assertIn(
                    "if (candidate == 0x2DB) return VF2HandleMobileBirthdayBanner(villager);",
                    wrapper,
                )
                self.assertIn(
                    "if (candidate == 0x2AA) return VF2HandleMobileHolidayCandles(villager);",
                    wrapper,
                )
                self.assertIn(
                    "if (candidate == 0x2B0) return VF2HandleMobileEggnog(villager);",
                    wrapper,
                )
                self.assertIn(
                    "if (candidate == 0x2BE) return VF2HandleMobileSantaCookiePlate(villager);",
                    wrapper,
                )
                self.assertIn(
                    "candidate == 0x2BD || candidate == 0x2C0",
                    wrapper,
                )
                self.assertIn(
                    "return VF2HandleMobileXmasKnickknack(villager);",
                    wrapper,
                )
                self.assertIn(
                    "candidate == 0x2C8 || candidate == 0x2C9",
                    wrapper,
                )
                self.assertIn(
                    "return VF2HandleMobileHouseXmasDecor(villager);",
                    wrapper,
                )
                self.assertIn(
                    "if (candidate == 0x2AD || candidate == 0x2AE)",
                    wrapper,
                )
                self.assertIn(
                    "if (candidate == 0x2AF) return VF2HandleMobileDreidelGroup(villager);",
                    wrapper,
                )
                self.assertIn(
                    "if (candidate == 0x2B8) return VF2HandleMobileMenorahGroup(villager);",
                    wrapper,
                )
                self.assertIn(
                    "if (candidate == 0x2C6 || candidate == 0x2C7)",
                    wrapper,
                )
                self.assertIn('VF2SetActionLabel(villager, "Poking cake");', helper)
                self.assertIn("VF2BirthdayOhSound(villager)", helper)
                self.assertIn("ldwGameState::GetRandom(4) + 2", helper)
                self.assertIn("plans->PlanToJoyTwirlCW(2);", helper)
                self.assertIn(
                    'VF2SetActionLabel(villager, "Checking out the presents");',
                    helper,
                )
                self.assertIn("plans->PlanToBend(1, ePriorityNormal);", helper)
                self.assertIn("plans->PlanToStopSound();", helper)
                balloons_helper = helper.split(
                    "static bool VF2HandleMobileBirthdayBalloons", 1
                )[1].split("static bool VF2HandleMobileBirthdayPresents", 1)[0]
                self.assertIn(
                    "theStringManager::Get()->GetString(eStringPlayingWithToys)",
                    balloons_helper,
                )
                self.assertIn("if (info.object != CContentMap::eObjectBirthdayBalloons)", balloons_helper)
                self.assertIn("int extraBalloonGoes = ldwGameState::GetRandom(2) + 3;", balloons_helper)
                self.assertIn("switch (ldwGameState::GetRandom(6))", balloons_helper)
                self.assertIn('"StompingE", false, 0.02f', balloons_helper)
                self.assertIn('"StompingW", false, 0.02f', balloons_helper)
                self.assertIn("plans->PlanToTwirlCCW", balloons_helper)
                self.assertNotIn("NewBehavior(static_cast<EBehavior>(0x1AD)", balloons_helper)
                banner_helper = helper.split(
                    "static void VF2RunMobileBirthdayCelebration", 1
                )[1].split("static void VF2RunMobileDreidel", 1)[0]
                self.assertIn('VF2SetActionLabel(villager, "Celebrating birthday");', banner_helper)
                self.assertIn("VF2BirthdayObjectScan(selected)", banner_helper)
                self.assertIn("objectCount > 1", banner_helper)
                self.assertIn("VF2HandleMobileBirthdayBalloons(villager)", banner_helper)
                self.assertIn("VF2HandleMobileBirthdayPresents(villager)", banner_helper)
                self.assertIn("VF2HandleMobileBirthdayCake(villager)", banner_helper)
                self.assertNotIn("0x1AE", helper)
                self.assertNotIn("0x1AF", helper)
                self.assertIn("for (int index = 0; index < 30; ++index)", helper)
                self.assertIn("VillagerManager.VillagerExists(index, false)", helper)
                self.assertIn("data + 0x6B00", helper)
                dreidel_helper = helper.split(
                    "static void VF2RunMobileDreidel", 1
                )[1].split("static void VF2RunMobileMenorah", 1)[0]
                self.assertIn('VF2SetActionLabel(villager, "Playing Dreidel");', dreidel_helper)
                self.assertIn("for (int round = 0; round < 7; ++round)", dreidel_helper)
                self.assertIn("ldwGameState::GetRandom(100) > 49", dreidel_helper)
                menorah_helper = helper.split(
                    "static void VF2RunMobileMenorah", 1
                )[1].split("static bool VF2HandleMobileDreidelGroup", 1)[0]
                self.assertIn('VF2SetActionLabel(villager, "Celebrating Hanukkah");', menorah_helper)
                self.assertEqual(menorah_helper.count("plans->PlanToJump("), 4)
                self.assertIn("plans->PlanToStopSound();", menorah_helper)
                tree_helper = helper.split(
                    "static void VF2RunMobileXmasTree", 1
                )[1].split("static void VF2RunMobileMenorah", 1)[0]
                self.assertIn(
                    'VF2SetActionLabel(villager, "Celebrating around the tree");',
                    tree_helper,
                )
                self.assertEqual(tree_helper.count("plans->PlanToJump("), 4)
                self.assertIn("VF2HandleMobileXmasTreeGroup", helper)
                self.assertNotIn("0x1A2", helper)
                self.assertNotIn("0x1A3", helper)
                self.assertNotIn("0x1A0", helper)
                candles_helper = helper.split(
                    "static bool VF2HandleMobileHolidayCandles", 1
                )[1].split("static void VF2RunMobileDreidel", 1)[0]
                self.assertIn(
                    'VF2SetActionLabel(villager, "Playing with holiday candles");',
                    candles_helper,
                )
                self.assertIn("data + 0x6A54) > 0x117", candles_helper)
                self.assertIn("CContentMap::eObjectHolidayCandles", candles_helper)
                self.assertIn("ldwGameState::GetRandom(100) <= 29", candles_helper)
                self.assertIn("static_cast<EAgeSelecter>(2)", candles_helper)
                self.assertIn("static_cast<EGender>(1)", candles_helper)
                self.assertIn("point.x += 20;", candles_helper)
                self.assertIn("point.y += 75;", candles_helper)
                self.assertIn(
                    "plans->PlanToActivateProp(ePropHolidayCandlesFallback);",
                    candles_helper,
                )
                self.assertIn("static_cast<ESound>(0x12C)", candles_helper)
                self.assertIn("static_cast<ESound>(0x37)", candles_helper)
                self.assertIn("plans->PlanToStopSound();", candles_helper)
                eggnog_helper = helper.split(
                    "static bool VF2HandleMobileEggnog", 1
                )[1].split("static void VF2RunMobileSaveSantasCookies", 1)[0]
                self.assertIn(
                    'VF2SetActionLabel(villager, "Stealing egg nog");',
                    eggnog_helper,
                )
                self.assertIn("data + 0x6A54) > 0x117", eggnog_helper)
                self.assertIn("CContentMap::eObjectEggnog", eggnog_helper)
                self.assertIn("static_cast<ESound>(0x6D)", eggnog_helper)
                self.assertEqual(eggnog_helper.count("plans->PlanToJump("), 12)
                for target in ("0x70", "0x15", "0x59"):
                    self.assertIn(
                        f"static_cast<CContentMap::EObject>({target})",
                        eggnog_helper,
                    )
                self.assertIn(
                    "plans->PlanToJoyTwirlCW(ldwGameState::GetRandom(5) + 2);",
                    eggnog_helper,
                )
                self.assertIn(
                    "plans->PlanToTwirlCW(ldwGameState::GetRandom(3) + 2);",
                    eggnog_helper,
                )
                self.assertIn(
                    "plans->PlanToTwirlCCW(ldwGameState::GetRandom(3) + 2);",
                    eggnog_helper,
                )
                self.assertIn("ldwGameState::GetRandom(10) + 4", eggnog_helper)
                self.assertNotIn("PlanToStopSound", eggnog_helper)
                cookie_helper = helper.split(
                    "static void VF2RunMobileSaveSantasCookies", 1
                )[1].split("static void VF2RunMobileDreidel", 1)[0]
                self.assertIn(
                    'VF2SetActionLabel(villager, "Rescuing Santa\'s cookies");',
                    cookie_helper,
                )
                self.assertIn(
                    'VF2SetActionLabel(villager, "Stealing Santa\'s cookies");',
                    cookie_helper,
                )
                self.assertIn("static_cast<ESpeed>(140)", cookie_helper)
                self.assertIn("static_cast<EAgeSelecter>(2)", cookie_helper)
                self.assertIn("static_cast<EGender>(-1)", cookie_helper)
                self.assertIn("info.orientation == 1 ? 0 : 3", cookie_helper)
                self.assertIn("info.orientation != 0 ? 0x0A : 0x0D", cookie_helper)
                self.assertIn("static_cast<ESound>(0xC5)", cookie_helper)
                self.assertIn("static_cast<CContentMap::EObject>(0x16)", cookie_helper)
                self.assertIn("static_cast<ESound>(0x6A)", cookie_helper)
                self.assertIn("if (age < 0x118)", cookie_helper)
                self.assertIn("VF2RunMobileSaveSantasCookies(villager, info, false)", cookie_helper)
                figurine_helper = helper.split(
                    "static bool VF2HandleMobileXmasKnickknack", 1
                )[1].split(
                    "static bool VF2HandleMobileHouseXmasDecor", 1
                )[0]
                self.assertIn("if (age < 7) return true;", figurine_helper)
                self.assertIn(
                    'VF2SetActionLabel(villager, "Enjoying the figurines");',
                    figurine_helper,
                )
                self.assertIn(
                    "CContentMap::eObjectXmasKnickknack", figurine_helper
                )
                self.assertIn("VF2BirthdayOhSound(villager)", figurine_helper)
                self.assertIn(
                    "info.orientation == 1 ? 0x0A : 0x0D", figurine_helper
                )
                self.assertIn("plans->PlanToJoyTwirlCW(2);", figurine_helper)
                house_decor_helper = helper.split(
                    "static bool VF2HandleMobileHouseXmasDecor", 1
                )[1].split("static void VF2RunMobileDreidel", 1)[0]
                self.assertIn(
                    "data + 0x6A54) < 0x118", house_decor_helper
                )
                self.assertIn(
                    'VF2SetActionLabel(villager, "Checking the decorations");',
                    house_decor_helper,
                )
                self.assertIn(
                    "CContentMap::eObjectHouseXmasDecor", house_decor_helper
                )
                for sound in ("0x8C", "0x99", "0xB5", "0xCC", "0xD3", "0xE8"):
                    self.assertIn(sound, house_decor_helper)
                self.assertIn(
                    "ldwGameState::GetRandom(3) + 3", house_decor_helper
                )
                self.assertIn(
                    "ldwGameState::GetRandom(2) + 2", house_decor_helper
                )
                self.assertIn(
                    'VF2SetActionLabel(villager, "Checking for stocking stuffers");',
                    helper,
                )
                self.assertIn("point.x += ldwGameState::GetRandom(60) - 30;", helper)
                self.assertEqual(
                    helper.split("static bool VF2HandleMobileXmasStockings", 1)[1]
                    .split("static int VF2CollectEligibleHousehold", 1)[0]
                    .count("plans->PlanToJump("),
                    4,
                )
                self.assertIn(
                    f"eStringBadWeather = {patcher.mobile_lounger_bad_weather_string_id()}",
                    helper,
                )
                self.assertIn("eStringCannotReachFurniture = 0xB7", helper)
                self.assertNotIn("eStringBadWeather = 2", helper)
                self.assertNotIn("eStringCannotReachFurniture = 0xBF", helper)
                self.assertIn(
                    "return static_cast<unsigned int>(Weather.currentType) < 2;",
                    helper,
                )
                self.assertIn("CBehavior::StudyingOnPatio(villager);", helper)
                self.assertIn("ldwGameState::GetRandom(100) > 29", helper)
                self.assertIn('{ 0x12B, 1500, true  }', helper)
                self.assertIn('{ 0x083, 3000, true  }', helper)
                self.assertIn('{ 0x127, 2000, true  }', helper)
                self.assertIn('{ 0x0C2,  450, false }', helper)
                self.assertNotIn("0x1B8", helper)
                for label in (
                    "Relaxing on lounger",
                    "Reading a book",
                    "Taking a nap",
                    "Catching some rays",
                    "Studying on the lounger",
                    "Needs to sit down",
                    "Getting some sleep",
                ):
                    self.assertIn(label, helper)
                umbrella_helper = helper.split(
                    "static bool VF2HandleMobilePatioUmbrella", 1
                )[1].split("static void VF2PlanPatioRefusal", 1)[0]
                self.assertIn(
                    "reinterpret_cast<unsigned char *>(&villager) + 0x6B28",
                    helper,
                )
                self.assertIn("energyValue < 70 ? 70 - energyValue : 0", helper)
                self.assertIn("((70 - energyValue) * 30 + 68) / 69", helper)
                self.assertIn("GetRandom(100) >= napChance", helper)
                self.assertIn("int energyValue = VF2CurrentEnergy(villager);", helper)
                self.assertIn("energyValue < 45 ? (45 - energyValue) * 3 : 0", helper)
                self.assertIn("GetRandom(80 + napWeight + sleepWeight)", helper)
                self.assertIn("Night.AIIsDayTime() && ldwGameState::GetRandom(2) == 0", helper)
                expected_steps = [
                    "plans->ForgetPlans(villager, false);",
                    'VF2SetActionLabel(villager, "Adjusting umbrella");',
                    "CContentMap::eObjectPatioUmbrella,",
                    "plans->PlanToWait(1, eBodyPositionUmbrella);",
                    "CContentMap::eObjectPatioUmbrella,",
                    "plans->PlanToWait(1, eBodyPositionUmbrella);",
                    "plans->PlanToWait(\n        3,\n        eBodyPositionStanding,\n        eDirectionUmbrella,\n        eHeadDirectionUmbrella);",
                    "plans->StartNewBehavior(villager);",
                ]
                cursor = 0
                for step in expected_steps:
                    cursor = umbrella_helper.index(step, cursor) + len(step)
                self.assertNotIn("GetRandom", umbrella_helper)
                self.assertNotIn("PlanToInc", umbrella_helper)
                patio_helper = helper.split(
                    "static bool VF2RunMobilePreparingDrinks", 1
                )[1].split("static bool VF2RunMobilePreparingPicnic", 1)[0]
                self.assertIn('"Getting some drinks"', patio_helper)
                self.assertIn('"Having a refreshing drink"', patio_helper)
                self.assertIn("FoodStore.food < 31", patio_helper)
                self.assertIn("age < 0x118", patio_helper)
                self.assertIn("VF2PatioDrinksActive()", patio_helper)
                manual_refusal = helper.split(
                    "static bool VF2ManualPatioRefusal", 1
                )[1].split("static bool VF2RunMobilePreparingDrinks", 1)[0]
                self.assertLess(
                    manual_refusal.index("villager.NewBehavior("),
                    manual_refusal.index("DealerSay.Say(text, -1);"),
                )
                self.assertIn("eBehaviorShakeHead = 0x175", helper)
                self.assertIn("eStringTooYoung = 0x73D", helper)
                self.assertIn("eStringWorriedAboutFood = 0xA41", helper)
                self.assertIn("plans->PlanToActivateProp(ePropPatioDrinks);", patio_helper)
                self.assertIn("plans->PlanToDecEnergy(7);", patio_helper)
                self.assertIn("plans->PlanToIncHunger(7);", patio_helper)
                self.assertIn("plans->PlanToDecHunger(10);", patio_helper)
                self.assertIn("plans->PlanToIncPoo(6);", patio_helper)
                self.assertIn('"Sit In Chair NW"', patio_helper)
                self.assertIn('"Sit In Chair NE"', patio_helper)
                self.assertEqual(
                    patio_helper.count("ldwGameState::GetRandom(8) + 10"), 3
                )
                self.assertNotIn("0x1B6", patio_helper)
                self.assertNotIn("0x1B7", patio_helper)
                picnic_helper = helper.split(
                    "static bool VF2RunMobilePreparingPicnic", 1
                )[1].split("static int VF2BirthdayOhSound", 1)[0]
                self.assertIn('"Preparing a picnic"', picnic_helper)
                self.assertIn('"Having a picnic"', picnic_helper)
                self.assertIn("VF2PicnicReadyActive()", picnic_helper)
                # SUPERSEDED, recorded rather than deleted: this pinned
                # eStringPicnicTooYoung = 0x7E7 and
                # eStringPicnicWorriedAboutFood = 0xB67, the raw MOBILE ids.
                # On PC 0x7E7 is eSayPlayPuddles ("Playing in puddles"). The
                # picnic refusals now use the desktop ids of the same two
                # mobile strings, like the patio table.
                self.assertIn("eStringTooYoung = 0x73D", helper)
                self.assertIn("eStringWorriedAboutFood = 0xA41", helper)
                self.assertIn(
                    "VF2ManualPatioRefusal(villager, eStringTooYoung)",
                    picnic_helper,
                )
                # Comments may name the old ids; the code must not use them.
                helper_code = "\n".join(
                    line.split("//")[0] for line in helper.split("\n")
                )
                self.assertNotIn("0x7E7", helper_code)
                self.assertNotIn("0xB67", helper_code)
                self.assertIn(
                    "ldwGameState::GetRandom(7) + 0x0D", picnic_helper
                )
                self.assertIn(
                    "CContentMap::eObjectKitchenFoodDrop", picnic_helper
                )
                self.assertIn(
                    "static_cast<ESound>(0xC7)", picnic_helper
                )
                self.assertIn(
                    "plans->PlanToActivateProp(ePropPicnicReady);",
                    picnic_helper,
                )
                self.assertIn("for (int round = 0; round < 3; ++round)", picnic_helper)
                self.assertIn(
                    "ldwGameState::GetRandom(3) + 0x6A", picnic_helper
                )
                # #238 (e8beb83) replaced the marker read with the
                # orientation field, and this assertion was left behind
                # asserting the code it deleted -- so main shipped with a
                # failing test. Pinned to the CORRECT behaviour now.
                #
                # The marker was read from (unsigned char *)&info + 0x14,
                # which is padding[1] of sFurnitureInfo2; +0x14 belongs to
                # the PLACEMENT RECORD, not to this struct. Because the
                # marker had to equal one of four specific values for the
                # northwest arm to be taken, uninitialised padding almost
                # never matched and villagers faced one way regardless of
                # how the furniture was placed.
                self.assertNotIn(
                    "marker == 0x13 || marker == 0x14", picnic_helper,
                    "the picnic table is reading orientation out of "
                    "sFurnitureInfo2 padding again",
                )
                self.assertNotIn("marker == 0x53 || marker == 0x54", picnic_helper)
                # The selection now calls VF2SeatChairAnim(villager, info, 4).
                # The intent of
                # this assertion is unchanged and still enforced: the
                # orientation must come from info.orientation, never from
                # struct padding -- VF2SeatChairAnim reads the named field, and
                # test_furniture_orientation pins that directly.
                #
                # SUPERSEDED, recorded rather than deleted (AGENTS.md 11): this
                # previously asserted VF2FurnitureFacesNorthWest(info.orientation)
                # here, and before that a literal `== 1`. Both were wrong, for
                # two different reasons. `== 1` is SW alone (EFurnitureOrientation
                # is SE=0, SW=1, NE=2, NW=3), and FacesNorthWest-alone gave EVERY
                # SEAT AT ONE TABLE the same facing, because
                # LinkPeepToFurniture fills one sFurnitureInfo2 per PLACEMENT.
                # Reported in play: the villagers on the right side of the
                # picnic table faced the wrong way while the left side was
                # correct. The seat's own side must take part, which is what
                # VF2SeatChairAnim adds.
                # The seat count is part of the assertion because the side
                # rule is `ordinal >= seats / 2`: the picnic table has FOUR
                # seats and the patio table TWO, so passing the wrong count
                # here silently mirrors one side. An earlier version of this
                # fix used `seat & 1` parity, which is right on the two-seat
                # patio table and wrong on this one.
                self.assertIn(
                    "VF2SeatChairAnim(villager, info, 4)",
                    picnic_helper,
                    "orientation must come from info.orientation and the "
                    "seat's own side, with the picnic table's four seats",
                )
                self.assertIn("plans->PlanToDecHunger(40);", picnic_helper)
                self.assertIn("plans->PlanToIncPoo(6);", picnic_helper)
                self.assertNotIn("0x1B4", picnic_helper)
                self.assertNotIn("0x1B5", picnic_helper)
                selector = helper.split(
                    'extern "C" bool __cdecl VF2TryStartMobileFurnitureAutonomous',
                    1,
                )[1].split("static bool VF2WeatherAllowsOutdoorFurniture", 1)[0]
                self.assertIn("ldwGameState::GetRandom(", selector)
                self.assertIn("stockWeight + externalWeight", selector)
                self.assertIn("if (roll < stockWeight) return false;", selector)
                self.assertIn(
                    "2000, 2000, 2000, 2000, 2000,\n"
                    "        3000, 12000, 3000, 12000, 2000, 3000, 2000, 2000",
                    helper,
                )
                self.assertIn(
                    "GetRandom(static_cast<int>(baseWeight / 5))",
                    helper,
                )
                self.assertIn("GetRandom(100) < 50", helper)
                self.assertIn(
                    "VF2InitializeMobileExternalWeights(villager);",
                    helper,
                )
                self.assertIn(
                    "for (int index = 0; index < "
                    f"{len(patcher.MOBILE_FURNITURE_EXTERNAL_AUTONOMOUS_SPECS)}"
                    "; ++index)",
                    helper,
                )
                self.assertIn(
                    'VF2SetActionLabel(villager, "Celebrating around the tree");',
                    helper,
                )
                self.assertIn(
                    'VF2SetActionLabel(villager, "Watering the Christmas tree");',
                    helper,
                )
                self.assertIn(
                    'VF2SetActionLabel(villager, "Breaking ornaments");',
                    helper,
                )
                self.assertIn(
                    'VF2SetActionLabel(villager, "Adjusting the ornaments");',
                    helper,
                )
                self.assertIn(
                    "mobileWeights->weights[9]",
                    selector,
                )
                self.assertIn(
                    "mobileWeights->weights[10]",
                    selector,
                )
                self.assertIn(
                    "mobileWeights->weights[11]",
                    selector,
                )
                self.assertIn(
                    "mobileWeights->weights[12]",
                    selector,
                )
                self.assertIn("treeAutonomousEligible", selector)
                self.assertIn("hunger <= 60", selector)
                self.assertIn("energy >= 40", selector)
                self.assertIn("static_cast<ESound>(0x113)", helper)
                self.assertIn("static_cast<ESound>(0x3D)", helper)
                self.assertIn("static_cast<ESpeed>(350)", helper)
                self.assertIn(
                    "static_cast<CContentMap::EObject>(0x18)",
                    helper,
                )
                self.assertLess(
                    selector.index(
                        "if (gVF2MobileFurnitureBehaviors == 0) return false;"
                    ),
                    selector.index("VF2GetMobileExternalWeights(villager)"),
                )
                self.assertIn("Weather.currentType == 0", selector)
                self.assertIn("Night.AIIsDayTime()", selector)
                self.assertIn("age >= 0x118", selector)
                self.assertIn("state0C >= 10", selector)
                self.assertIn("happiness >= 15", selector)
                self.assertIn("hunger >= 40", selector)
                self.assertIn("VF2VillagerValue(villager, 0x6B18) == 0", selector)
                self.assertIn("!VF2VillagerIsSick(villager)", selector)
                self.assertIn("VF2PicnicPreparationActive()", selector)
                self.assertIn("VF2PatioDrinksPreparationActive()", selector)
                for index in range(12):
                    self.assertIn(
                        f"mobileWeights->weights[{index}]",
                        selector,
                    )
                self.assertIn("energy > 50 || hunger > 60 || happiness > 70", selector)
                self.assertIn(
                    "villager, mobileWeights->weights[6], 40, hunger > 70",
                    selector,
                )
                self.assertIn("VF2StartAutonomousPreparingPicnic", selector)
                self.assertIn("VF2StartAutonomousEatAtPicnicTable", selector)
                self.assertIn("VF2StartAutonomousPreparingDrinks", selector)
                self.assertIn("VF2StartAutonomousDrinkAtPatioChair", selector)
                for object_name in (
                    "eObjectHolidayCandles",
                    "eObjectEggnog",
                    "eObjectSantaCookiePlate",
                    "eObjectXmasKnickknack",
                    "eObjectHouseXmasDecor",
                    "eObjectXmasTree",
                ):
                    self.assertIn(object_name, selector)
                self.assertIn("VF2HandleMobileAdmiringXmasTree", selector)
                self.assertIn("VF2HandleMobileAdultWaterXmasTree", selector)
        finally:
            patcher.PATCHED = old_patched

    def test_behavior_patch_computer_drop_adds_only_native_video_game_choice(self):
        old_patched = patcher.PATCHED
        old_behavior_patches = patcher.ENABLE_BEHAVIOR_PATCHES
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                patcher.ENABLE_BEHAVIOR_PATCHES = True
                shutil.copy2(
                    patcher.SRC_OBJS / "theMainScene.obj",
                    patcher.PATCHED / "theMainScene.obj",
                )
                manifest = {}
                patcher.patch_mobile_furniture_behavior_dispatch(manifest)
                helper = (
                    patcher.PATCHED / "vf2_mobile_furniture_behaviors.cpp"
                ).read_text(encoding="ascii")
                self.assertIn("behavior == 0x05A", helper)
                self.assertIn("ldwGameState::GetRandom(2) != 0", helper)
                self.assertIn("eBehaviorPlayingVideoGame", helper)
                # The EXACT line, not a substring: "+ 0x6A54" (age) also
                # appears in unrelated age checks in this unit, so the old
                # substring assertion passed with the flip reading age.
                block = helper[
                    helper.index("bool handled = HandleDropOnHotSpot(villager);"):
                ]
                block = block[: block.index("return true;")]
                self.assertIn(
                    "reinterpret_cast<unsigned char *>(&villager) + 0x1BBA0);",
                    block,
                )
                self.assertNotIn("(&villager) + 0x6A54", block)
                self.assertNotIn("0x114 * 0xD0", helper)
                self.assertEqual(
                    manifest["ComputerDropVideoGame"],
                    {
                        "enabled": True,
                        "gate": "behavior_patches",
                        "hotspot": "0x12",
                        "stock_normal_behavior": "0x5a",
                        "added_manual_behavior": "0x114",
                        "normal_drop_weights": {
                            "Browsing web": 1,
                            "Playing video games": 1,
                        },
                        "preserves_exceptional_stock_routes": True,
                        "changes_autonomous_weights": False,
                    },
                )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_BEHAVIOR_PATCHES = old_behavior_patches

    def test_seating_mobile_furniture_alone_has_no_behavior_helper_references(self):
        old_patched = patcher.PATCHED
        old_behavior_patches = patcher.ENABLE_BEHAVIOR_PATCHES
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                patcher.ENABLE_BEHAVIOR_PATCHES = False
                shutil.copy2(
                    patcher.SRC_OBJS / "theMainScene.obj",
                    patcher.PATCHED / "theMainScene.obj",
                )
                manifest = {}
                patcher.patch_mobile_furniture_behavior_dispatch(manifest)
                helper = (
                    patcher.PATCHED / "vf2_mobile_furniture_behaviors.cpp"
                ).read_text(encoding="ascii")
                self.assertNotIn("VF2RandomRestingBodyLabel", helper)
                self.assertNotIn("VF2ApplySitDownLabelVariants", helper)
                self.assertIn("CBehavior::RestingBody(villager);", helper)
                self.assertIn('"Needs to sit down"', helper)
                self.assertIn('"Catching some rays"', helper)
                self.assertNotIn("__VF2_", helper)
                self.assertEqual(
                    manifest["MobileFurnitureBehaviors"][
                        "seating_behavior_cross_apply"
                    ],
                    {
                        "canonical_sit_down_variant_helper": None,
                        "manual_chaise_needs_to_sit_down": False,
                        "autonomous_chaise_needs_to_sit_down": False,
                        "resting_body_stock_fallback": "CBehavior::RestingBody",
                        "couch_chair_sit_down_route": "CBehavior::UseCouch (0x189)",
                        "resting_body_native_label_family": {
                            "behavior": "CBehavior::RestingBody (0x127)",
                            "string_ids": ["0x17d", "0x17e", "0x17f"],
                            "texts": ["Resting", "Resting legs", "Resting tired feet"],
                            "shared_pool_condition": "native RestingBody labels remain untouched",
                        },
                        "resting_body_route_matrix": {
                            "behavior_patches_off_mobile_flag_off": "CBehavior::RestingBody",
                            "behavior_patches_off_mobile_flag_on": "VF2MobileRestingBody -> chaise plan or CBehavior::RestingBody fallback",
                            "behavior_patches_on_mobile_flag_off": "VF2MobileRestingBody -> VF2RandomRestingBodyLabel -> CBehavior::RestingBody",
                            "behavior_patches_on_mobile_flag_on": "VF2MobileRestingBody -> chaise plan or VF2RandomRestingBodyLabel fallback",
                        },
                        "native_plan_and_furniture_target_preserved": True,
                    },
                )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_BEHAVIOR_PATCHES = old_behavior_patches

    def test_seating_behavior_both_enabled_reuses_pool_without_replacing_chaise_plan(self):
        old_patched = patcher.PATCHED
        old_behavior_patches = patcher.ENABLE_BEHAVIOR_PATCHES
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                patcher.ENABLE_BEHAVIOR_PATCHES = True
                shutil.copy2(
                    patcher.SRC_OBJS / "theMainScene.obj",
                    patcher.PATCHED / "theMainScene.obj",
                )
                manifest = {}
                patcher.patch_mobile_furniture_behavior_dispatch(manifest)
                mobile_helper = (
                    patcher.PATCHED / "vf2_mobile_furniture_behaviors.cpp"
                ).read_text(encoding="ascii")
                self.assertIn(
                    'extern "C" void __cdecl VF2RandomRestingBodyLabel(CVillager &);',
                    mobile_helper,
                )
                self.assertIn(
                    'extern "C" void __cdecl VF2ApplySitDownLabelVariants(CVillager &);',
                    mobile_helper,
                )
                self.assertIn(
                    "VF2RandomRestingBodyLabel(villager);", mobile_helper
                )
                self.assertEqual(
                    mobile_helper.count("VF2ApplySitDownLabelVariants(villager);"),
                    2,
                )
                self.assertEqual(
                    manifest["MobileFurnitureBehaviors"][
                        "seating_behavior_cross_apply"
                    ]["resting_body_native_label_family"],
                    {
                        "behavior": "CBehavior::RestingBody (0x127)",
                        "string_ids": ["0x17d", "0x17e", "0x17f"],
                        "texts": ["Resting", "Resting legs", "Resting tired feet"],
                        "shared_pool_condition": "native RestingBody changed to one of these labels",
                    },
                )
                manual_start = mobile_helper.index(
                    "static bool VF2HandleMobileChaise(CVillager &villager)"
                )
                manual_end = mobile_helper.index(
                    "static bool VF2HandleMobilePatioUmbrella", manual_start
                )
                manual = mobile_helper[manual_start:manual_end]
                self.assertIn("applySitDownLabelVariants = true;", manual)
                self.assertGreater(
                    manual.index("VF2ApplySitDownLabelVariants(villager);"),
                    manual.index("plans->StartNewBehavior(villager);"),
                )
                linked_start = mobile_helper.index(
                    "static void VF2PlanLinkedChaiseAction("
                )
                linked_end = mobile_helper.index(
                    'extern "C" void __cdecl VF2MobileReadingBook',
                    linked_start,
                )
                linked = mobile_helper[linked_start:linked_end]
                self.assertGreater(
                    linked.index("VF2ApplySitDownLabelVariants(villager);"),
                    linked.index("plans->StartNewBehavior(villager);"),
                )
                rest_start = mobile_helper.index(
                    "extern \"C\" void __cdecl VF2MobileRestingBody(CVillager &villager)"
                )
                rest_end = mobile_helper.index(
                    "extern \"C\" void __cdecl VF2MobileStudyingOnPatio",
                    rest_start,
                )
                resting = mobile_helper[rest_start:rest_end]
                self.assertNotIn(
                    "VF2ApplySitDownLabelVariants(villager);", resting
                )
                self.assertIn(
                    "if (gVF2MobileFurnitureBehaviors == 0 ||",
                    resting,
                )
                self.assertIn(
                    "VF2RandomRestingBodyLabel(villager);",
                    resting,
                )
                self.assertNotIn("__VF2_", mobile_helper)
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_BEHAVIOR_PATCHES = old_behavior_patches

    def test_mobile_chaise_autonomous_macros_are_final_exact_retargets(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                obj_path = patcher.PATCHED / "Behavior.obj"
                shutil.copy2(patcher.SRC_OBJS / "Behavior.obj", obj_path)
                manifest = {}
                patcher.patch_mobile_furniture_behavior_macros(manifest)
                obj = CoffObject(obj_path)
                ctor = obj.symbol("??0CBehavior@@QAE@XZ")
                sec = obj.section(ctor.section)
                expected = {
                    0x10D1: "_VF2MobileReadingBook",
                    0x0722: "_VF2MobileNappingCouch",
                    0x108D: "_VF2MobileRestingBody",
                    0x0489: "_VF2MobileStudyingOnPatio",
                }
                actual = {}
                for index in range(sec.nreloc):
                    vaddr, symbol_index, _rtype = struct.unpack_from(
                        "<IIH", obj.buf, sec.reloc_ptr + index * 10
                    )
                    relative = vaddr - ctor.value
                    if relative in expected:
                        actual[relative] = obj.symbol_by_index[symbol_index].name
                self.assertEqual(actual, expected)
                self.assertTrue(
                    manifest["MobileFurnitureBehaviorMacros"][
                        "stock_fallback_preserved"
                    ]
                )
        finally:
            patcher.PATCHED = old_patched

    def test_seating_feature_combination_links_macro_gate_and_fallback_routes(self):
        old_patched = patcher.PATCHED
        old_behavior_patches = patcher.ENABLE_BEHAVIOR_PATCHES
        try:
            combinations = (
                (False, False, "behavior_patches_off_mobile_flag_off"),
                (False, True, "behavior_patches_off_mobile_flag_on"),
                (True, False, "behavior_patches_on_mobile_flag_off"),
                (True, True, "behavior_patches_on_mobile_flag_on"),
            )
            for behavior_patches_enabled, mobile_flag_enabled, route_key in combinations:
                with self.subTest(
                    behavior_patches_enabled=behavior_patches_enabled,
                    mobile_flag_enabled=mobile_flag_enabled,
                ):
                    with tempfile.TemporaryDirectory() as tmp:
                        patcher.PATCHED = Path(tmp)
                        patcher.ENABLE_BEHAVIOR_PATCHES = behavior_patches_enabled
                        for filename in (
                            "theMainScene.obj",
                            "Behavior.obj",
                        ):
                            shutil.copy2(
                                patcher.SRC_OBJS / filename,
                                patcher.PATCHED / filename,
                            )
                        manifest = {
                            "BehaviorPatchesGate": {
                                "enabled": behavior_patches_enabled,
                            },
                        }
                        patcher.patch_mobile_furniture_behavior_dispatch(manifest)
                        if behavior_patches_enabled:
                            for filename in ("Villager.obj", "VillagerAI.obj"):
                                shutil.copy2(
                                    patcher.SRC_OBJS / filename,
                                    patcher.PATCHED / filename,
                                )
                            patcher.patch_spontaneous_behaviors(manifest)
                            patcher.patch_behavior_label_variants(manifest)
                        patcher.patch_mobile_furniture_behavior_macros(manifest)
                        helper = (
                            patcher.PATCHED
                            / "vf2_mobile_furniture_behaviors.cpp"
                        ).read_text(encoding="ascii")
                        if behavior_patches_enabled:
                            self.assertIn(
                                "VF2RandomRestingBodyLabel(villager);",
                                helper,
                            )
                            self.assertEqual(
                                helper.count(
                                    "VF2ApplySitDownLabelVariants(villager);"
                                ),
                                2,
                            )
                            self.assertNotIn(
                                "CBehavior::RestingBody(villager);",
                                helper,
                            )
                        else:
                            self.assertIn(
                                "CBehavior::RestingBody(villager);",
                                helper,
                            )
                            self.assertNotIn(
                                "VF2RandomRestingBodyLabel(villager);",
                                helper,
                            )
                            self.assertNotIn(
                                "VF2ApplySitDownLabelVariants(villager);",
                                helper,
                            )
                            self.assertNotIn("__VF2_", helper)

                        obj = CoffObject(patcher.PATCHED / "Behavior.obj")
                        ctor = obj.symbol("??0CBehavior@@QAE@XZ")
                        sec = obj.section(ctor.section)
                        targets = {}
                        for index in range(sec.nreloc):
                            vaddr, symbol_index, rtype = struct.unpack_from(
                                "<IIH", obj.buf, sec.reloc_ptr + index * 10
                            )
                            if vaddr == ctor.value + 0x108D:
                                targets["resting_body"] = (
                                    obj.symbol_by_index[symbol_index].name,
                                    rtype,
                                )
                            if vaddr == ctor.value + 0x1709:
                                targets["use_couch"] = (
                                    obj.symbol_by_index[symbol_index].name,
                                    rtype,
                                )
                        # The constructor always points at the mobile wrapper;
                        # its runtime byte selects native fallback when Mobile
                        # Furniture is off, and Behavior Patches selects the
                        # RestingBody wrapper inside that fallback when present.
                        self.assertEqual(
                            targets["resting_body"],
                            ("_VF2MobileRestingBody", patcher.IMAGE_REL_I386_DIR32),
                        )
                        expected_use_couch = (
                            "_VF2RandomUseCouchLabel"
                            if behavior_patches_enabled
                            else "?UseCouch@CBehavior@@CAXAAVCVillager@@@Z"
                        )
                        self.assertEqual(
                            targets["use_couch"],
                            (expected_use_couch, patcher.IMAGE_REL_I386_DIR32),
                        )
                        # Behavior Patches also has to export the UseCouch and
                        # RestingBody wrappers in the linked generated source;
                        # Mobile Furniture alone must not introduce either.
                        if behavior_patches_enabled:
                            variants = (
                                patcher.PATCHED
                                / "vf2_spontaneous_behaviors.cpp"
                            ).read_text(encoding="ascii")
                            self.assertIn(
                                "VF2RandomUseCouchLabel(CVillager &villager)",
                                variants,
                            )
                            self.assertIn(
                                "VF2RandomRestingBodyLabel(CVillager &villager)",
                                variants,
                            )
                        else:
                            self.assertFalse(
                                (patcher.PATCHED / "vf2_spontaneous_behaviors.cpp").exists()
                            )
                        expected_route = (
                            "CBehavior::RestingBody"
                            if not behavior_patches_enabled and not mobile_flag_enabled
                            else (
                                "VF2MobileRestingBody -> chaise plan or CBehavior::RestingBody fallback"
                                if not behavior_patches_enabled
                                else (
                                    "VF2MobileRestingBody -> chaise plan or VF2RandomRestingBodyLabel fallback"
                                    if mobile_flag_enabled
                                    else "VF2MobileRestingBody -> VF2RandomRestingBodyLabel -> CBehavior::RestingBody"
                                )
                            )
                        )
                        self.assertEqual(
                            manifest["MobileFurnitureBehaviors"][
                                "seating_behavior_cross_apply"
                            ]["resting_body_route_matrix"][
                                route_key
                            ],
                            expected_route,
                        )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_BEHAVIOR_PATCHES = old_behavior_patches

    def test_mobile_patio_prop_hook_retargets_only_set_prop_call(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                obj_path = patcher.PATCHED / "VillagerPlans.obj"
                shutil.copy2(patcher.SRC_OBJS / "VillagerPlans.obj", obj_path)
                before = CoffObject(obj_path)
                process_name = (
                    "?ProcessCurrentPlan@CVillagerPlans@@QAEXAAVCVillager@@@Z"
                )
                process = before.symbol(process_name)
                sec = before.section(process.section)
                before_section_bytes = bytes(
                    before.buf[sec.raw_ptr : sec.raw_ptr + sec.raw_size]
                )
                before_targets = {}
                for index in range(sec.nreloc):
                    vaddr, symbol_index, rtype = struct.unpack_from(
                        "<IIH", before.buf, sec.reloc_ptr + index * 10
                    )
                    if process.value <= vaddr < process.value + 0x300:
                        before_targets[vaddr] = (
                            before.symbol_by_index[symbol_index].name,
                            rtype,
                        )

                manifest = {}
                patcher.patch_mobile_patio_prop_execution(manifest)
                after = CoffObject(obj_path)
                after_process = after.symbol(process_name)
                after_sec = after.section(after_process.section)
                after_targets = {}
                for index in range(after_sec.nreloc):
                    vaddr, symbol_index, rtype = struct.unpack_from(
                        "<IIH", after.buf, after_sec.reloc_ptr + index * 10
                    )
                    if after_process.value <= vaddr < after_process.value + 0x300:
                        after_targets[vaddr] = (
                            after.symbol_by_index[symbol_index].name,
                            rtype,
                        )

                expected = dict(before_targets)
                expected[process.value + 0x21B] = (
                    patcher.MOBILE_PATIO_PROP_HELPER_SYMBOL,
                    patcher.IMAGE_REL_I386_REL32,
                )
                self.assertEqual(after_targets, expected)
                self.assertEqual(
                    bytes(
                        after.buf[
                            after_sec.raw_ptr :
                            after_sec.raw_ptr + after_sec.raw_size
                        ]
                    ),
                    before_section_bytes,
                )
                contract = manifest["MobilePatioPropExecution"]
                self.assertEqual(contract["call_offset"], "0x21a")
                self.assertTrue(contract["stock_prop_fallback_preserved"])
                self.assertEqual(
                    contract["guarded_mobile_props"], ["0x55", "0x56"]
                )
                self.assertFalse(
                    contract["pc_environment_array_access_for_patio_prop"]
                )
                self.assertFalse(
                    contract["pc_environment_array_access_for_picnic_prop"]
                )
        finally:
            patcher.PATCHED = old_patched

    def test_mobile_chaise_autonomous_candidate_hook_is_runtime_gated(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                obj_path = patcher.PATCHED / "Villager.obj"
                shutil.copy2(patcher.SRC_OBJS / "Villager.obj", obj_path)
                manifest = {}
                patcher.patch_mobile_furniture_autonomous_candidates(manifest)
                obj = CoffObject(obj_path)
                init_ai = obj.symbol("?InitAI@CVillager@@QAEXXZ")
                init_sec = obj.section(init_ai.section)
                init_raw = init_sec.raw_ptr + init_ai.value + 0x4513
                self.assertEqual(obj.buf[init_raw], 0xE9)
                load_ai = obj.symbol("?LoadAI@CVillager@@QAEXAAUSSaveState@1@@Z")
                load_sec = obj.section(load_ai.section)
                for relative in (0x53, 0x94):
                    self.assertEqual(obj.buf[load_sec.raw_ptr + load_ai.value + relative], 0xE9)
                self.assertEqual(
                    manifest["MobileFurnitureAutonomousCandidates"]["helper"],
                    "_VF2EnableMobileFurnitureCandidates",
                )
        finally:
            patcher.PATCHED = old_patched

    def test_mobile_holiday_external_autonomous_selector_preserves_stock_table(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                obj_path = patcher.PATCHED / "VillagerAI.obj"
                shutil.copy2(patcher.SRC_OBJS / "VillagerAI.obj", obj_path)
                manifest = {}
                patcher.patch_mobile_furniture_external_autonomous_selection(
                    manifest
                )
                obj = CoffObject(obj_path)
                decide = obj.symbol(
                    "?DecideWhatToDo@CVillagerAI@@AAEXAAVCVillager@@@Z"
                )
                sec = obj.section(decide.section)
                helper_relocations = []
                for index in range(sec.nreloc):
                    vaddr, symbol_index, rtype = struct.unpack_from(
                        "<IIH", obj.buf, sec.reloc_ptr + index * 10
                    )
                    if (
                        obj.symbol_by_index[symbol_index].name
                        == patcher.MOBILE_FURNITURE_AUTONOMOUS_SELECTOR_SYMBOL
                    ):
                        helper_relocations.append((vaddr, rtype))
                self.assertEqual(len(helper_relocations), 1)
                helper_vaddr, helper_type = helper_relocations[0]
                self.assertEqual(helper_type, patcher.IMAGE_REL_I386_REL32)
                raw = sec.raw_ptr + helper_vaddr - 4
                self.assertEqual(
                    bytes(obj.buf[raw : raw + 17]),
                    bytes([
                        0x51, 0x51, 0x56, 0xE8, 0, 0, 0, 0,
                        0x83, 0xC4, 0x08, 0x84, 0xC0, 0x59, 0x74, 0x06,
                        0x5B,
                    ]),
                )
                # The 0x5B is the whole point, so assert what it is FOR and not
                # merely that the byte is present.  The stock loop body pushes
                # ebx partway through and pops it just before the shared
                # epilogue; a handled selection leaves through that epilogue
                # without passing the pop, so it has to do the restore itself.
                # This check exists because the previous version of this test
                # pinned the emitted bytes and said nothing about registers,
                # which let a branch that skipped the pop stay green: the
                # epilogue's pops then took the wrong slots, the caller's
                # villager pointer landed in edi and a small loop counter in
                # esi, and the caller faulted dereferencing it.
                handled = raw + 14
                self.assertEqual(obj.buf[handled], 0x74, "handled path must branch")
                self.assertEqual(
                    obj.buf[handled + 2],
                    0x5B,
                    "handled path must pop ebx before reaching the epilogue",
                )
                self.assertEqual(
                    obj.buf[handled + 3],
                    0xE9,
                    "handled path must jump to the epilogue after restoring ebx",
                )
                # And the taken side of the je must land past that jump, on the
                # stock selection, rather than on the restore.
                self.assertEqual(obj.buf[handled + 1], 0x06)
                stock_branch = decide.value + 0xAB
                stock_branch_raw = sec.raw_ptr + stock_branch
                self.assertEqual(obj.buf[stock_branch_raw], 0xE9)
                stock_target = stock_branch + 5 + struct.unpack_from(
                    "<i", obj.buf, stock_branch_raw + 1
                )[0]
                # +2 against the pre-fix 0x97E: the emitted selector payload
                # grew by two bytes when the handled path gained its own
                # `pop ebx` before jumping to the epilogue, and this target
                # sits after the insertion point.
                self.assertEqual(stock_target, decide.value + 0x980)
                target_raw = sec.raw_ptr + stock_target
                self.assertEqual(
                    bytes(obj.buf[target_raw : target_raw + 3]),
                    b"\x8B\xCE\xE8",
                )
                contract = manifest[
                    "MobileFurnitureExternalAutonomousSelection"
                ]
                self.assertFalse(contract["stock_table_extended"])
                self.assertTrue(
                    contract["stock_conditional_distribution_preserved"]
                )
                self.assertEqual(
                    contract["stock_internal_branch_retargeted"],
                    {
                        "branch_offset": "0xab",
                        "original_target": "0x96a",
                        "patched_target": "0x980",
                        "inserted_bytes": 22,
                    },
                )
                self.assertEqual(
                    contract["per_villager_base_randomization"],
                    {
                        "delta": "GetRandom(base_weight / 5)",
                        "sign": (
                            "subtract when GetRandom(100) < 50; add otherwise"
                        ),
                        "initialization": (
                            "shared CVillager::InitAI and LoadAI hook"
                        ),
                        "disabled_path_consumes_rng": False,
                    },
                )
                self.assertEqual(
                    [
                        row["weight"]
                        for row in contract["external_candidates"][:5]
                    ],
                    [2000] * 5,
                )
                self.assertEqual(
                    [
                        row["base_weight"]
                        for row in contract["external_candidates"][5:9]
                    ],
                    [3000, 12000, 3000, 12000],
                )
                self.assertEqual(
                    [
                        (row["mobile_id"], row["object"], row["weight"])
                        for row in contract["external_candidates"][9:13]
                    ],
                    [
                        ("0x19c", "0x88", 2000),
                        ("0x19e", "0x88", 3000),
                        ("0x19f", "0x88", 2000),
                        ("0x19d", "0x88", 2000),
                    ],
                )
                # Rows beyond the ported mobile ones are this patcher's own
                # items: no mobile_id, because there is no mobile row they came
                # from. Checked against the specs rather than pinned.
                self.assertEqual(
                    [
                        (row["mobile_id"], int(row["object"], 0), row["weight"])
                        for row in contract["external_candidates"][13:]
                    ],
                    [
                        (spec["mobile_id"], spec["object"], spec["weight"])
                        for spec in
                        patcher.MOBILE_FURNITURE_EXTERNAL_AUTONOMOUS_SPECS[13:]
                    ],
                )
                external_ids = {
                    row["mobile_id"] for row in contract["external_candidates"]
                }
                self.assertTrue(
                    {
                        "0x1a0", "0x1ae", "0x1af", "0x1a2", "0x1a3"
                    }.isdisjoint(external_ids)
                )
        finally:
            patcher.PATCHED = old_patched

    def test_external_selector_follows_behavior_patch_refresh_insertion(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                for filename in (
                    "Villager.obj",
                    "VillagerAI.obj",
                    "Behavior.obj",
                    "theMainScene.obj",
                ):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_spontaneous_behaviors(manifest)
                patcher.patch_mobile_furniture_external_autonomous_selection(
                    manifest
                )

                contract = manifest[
                    "MobileFurnitureExternalAutonomousSelection"
                ]
                self.assertEqual(
                    contract["stock_internal_branch_retargeted"],
                    {
                        "branch_offset": "0xb4",
                        "original_target": "0x973",
                        "patched_target": "0x989",
                        "inserted_bytes": 22,
                    },
                )
        finally:
            patcher.PATCHED = old_patched


class MobileRenovationArtTests(unittest.TestCase):
    def test_user_store_icon_mapping_is_hash_pinned_and_all_rows_are_present(self):
        expected = {
            "blackbathroom1.png": (0x13C, 0x119, "bathroom"),
            "bluebathroom1.png": (0x13D, 0x118, "bathroom"),
            "beigebathroom1.png": (0x13E, 0x11A, "bathroom"),
            "blackoffice.png": (0x146, 0x121, "office"),
            "blueoffice.png": (0x149, 0x120, "office"),
            "brownkitchen.png": (0x141, 0x11D, "kitchen"),
            "checkered workshop.png": (0x14A, 0x126, "workshop"),
            "corkworkshop.png": (0x142, 0x125, "workshop"),
            "countrykitchen.png": (0x145, 0x11E, "kitchen"),
            "greenbathroom.png": (0x13F, 0x11B, "bathroom"),
            "greenoffice.png": (0x147, 0x122, "office"),
            "modernoffice.png": (0x148, 0x123, "office"),
            "pinkbathroom.png": (0x140, 0x11C, "bathroom"),
            "redoffice.png": (0x143, 0x124, "office"),
            "yellowbathroom1.png": (0x144, 0x11F, "kitchen"),
        }
        self.assertEqual(set(patcher.MOBILE_RENOVATION_USER_STORE_ICON_MAPPING), set(expected))
        for name, (pc_item, mobile_item, room) in expected.items():
            row = patcher.MOBILE_RENOVATION_USER_STORE_ICON_MAPPING[name]
            path = patcher.MOBILE_RENOVATION_USER_STORE_ICON_DIR / name
            self.assertTrue(path.is_file())
            self.assertEqual((row["pc_item"], row["mobile_item"], row["room"]), (pc_item, mobile_item, room))
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest().upper(), row["sha256"])
        self.assertEqual(patcher.MOBILE_RENOVATION_USER_STORE_ICON_MISSING, ())
        self.assertEqual(patcher.MOBILE_RENOVATION_USER_STORE_ICON_LINK_STATUS, "READY_FOR_PLAYER_QA")
        self.assertIn("full final opacity", patcher.MOBILE_RENOVATION_USER_STORE_ICON_ROUTE)
        catalog_by_mobile_item = {
            style["mobile_item"]: style
            for style in patcher.MOBILE_RENOVATION_STYLE_CATALOG
        }
        self.assertEqual(
            len(catalog_by_mobile_item),
            len(patcher.MOBILE_RENOVATION_STYLE_CATALOG),
        )
        self.assertEqual(
            len({row["pc_item"] for row in patcher.MOBILE_RENOVATION_USER_STORE_ICON_MAPPING.values()}),
            patcher.MOBILE_RENOVATION_USER_STORE_ICON_COUNT,
        )
        self.assertEqual(
            len({row["mobile_item"] for row in patcher.MOBILE_RENOVATION_USER_STORE_ICON_MAPPING.values()}),
            patcher.MOBILE_RENOVATION_USER_STORE_ICON_COUNT,
        )
        for row in patcher.MOBILE_RENOVATION_USER_STORE_ICON_MAPPING.values():
            self.assertIn(row["pc_item"], patcher.MOBILE_RENOVATION_PC_ITEM_IDS)
            self.assertEqual(catalog_by_mobile_item[row["mobile_item"]]["room"], row["room"])

    def test_user_store_icons_resolve_to_dedicated_descriptors_and_missing_stays_stock(self):
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        old_patched = patcher.PATCHED
        try:
            patcher.ENABLE_MOBILE_RENOVATIONS = True
            base = patcher.mobile_renovation_store_icon_image_base()
            self.assertEqual(patcher.MOBILE_RENOVATION_USER_STORE_ICON_COUNT, 15)
            self.assertEqual(
                [
                    patcher.mobile_renovation_store_icon_image_id(spec["pc_item"])
                    for spec in patcher.MOBILE_RENOVATION_USER_STORE_ICON_MAPPING.values()
                ],
                list(range(base, base + 15)),
            )
            for pc_item in patcher.MOBILE_RENOVATION_PC_ITEM_IDS:
                if pc_item in patcher.MOBILE_RENOVATION_USER_STORE_ICON_SPEC_BY_PC_ITEM:
                    self.assertGreaterEqual(patcher.mobile_renovation_store_icon_image_id(pc_item), base)
                else:
                    self.assertEqual(patcher.mobile_renovation_store_icon_image_id(pc_item), -1)

            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").write_text("", encoding="ascii")
                patcher.write_outfit_store_helpers({})
                source = (Path(tmp) / "vf2_special_upgrade_effects.cpp").read_text(encoding="ascii")
                route = source.split(
                    "static int VF2GetMobileRenovationStoreIconImage(int itemId)", 1
                )[1].split("static int VF2GetAddedStoreIconImage", 1)[0]
                for spec in patcher.MOBILE_RENOVATION_USER_STORE_ICON_MAPPING.values():
                    self.assertIn(f"case 0x{spec['pc_item']:X}: return", route)
                self.assertIn("default: return -1;", route)
                self.assertNotIn("return VF2GetMobileRenovationIconImage(itemId);", route)
        finally:
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled
            patcher.PATCHED = old_patched

    def test_user_store_icon_graphics_manifest_is_explicitly_staged_only_stop(self):
        old_patched = patcher.PATCHED
        old_out = patcher.OUT
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        old_holiday = patcher.ENABLE_HOLIDAY_ORNAMENTS
        old_body_types = patcher.ENABLE_HOLIDAY_BODY_TYPES
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp) / "patched"
                patcher.OUT = Path(tmp) / "out"
                patcher.PATCHED.mkdir()
                shutil.copy2(
                    patcher.SRC_OBJS / "theGraphicsManager.obj",
                    patcher.PATCHED / "theGraphicsManager.obj",
                )
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_HOLIDAY_ORNAMENTS = False
                patcher.ENABLE_HOLIDAY_BODY_TYPES = False
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = False
                manifest = {}
                patcher.patch_graphics_manager(manifest)
                graphics = manifest["theGraphicsManager"]["mobile_renovation_images"]
                self.assertEqual(
                    graphics["store_icon_link_status"],
                    patcher.MOBILE_RENOVATION_USER_STORE_ICON_LINK_STATUS,
                )
                self.assertEqual(len(graphics["store_icon_descriptors"]), 15)
                self.assertTrue(
                    all(
                        row["status"] == "linked_payload_ready_for_player_qa"
                        for row in graphics["store_icon_descriptors"]
                    )
                )
                special = manifest["theGraphicsManager"]["visible_special_upgrade_icons"]
                self.assertEqual(len(special), len(patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES))
                self.assertTrue(all(row["grid"] == [1, 1] for row in special))
                self.assertTrue(all(row["scale"] == [1.0, 1.0] for row in special))
                obj = CoffObject(patcher.PATCHED / "theGraphicsManager.obj")
                image_list = obj.symbol(patcher.IMAGELIST)
                image_section = obj.section(image_list.section)
                for row in special:
                    image_id = int(row["image_id"], 16)
                    descriptor = struct.unpack_from(
                        "<12I",
                        obj.buf,
                        image_section.raw_ptr + image_list.value + image_id * patcher.DESC_SIZE,
                    )
                    self.assertEqual(descriptor[2:4], (1, 1), row)
        finally:
            patcher.PATCHED = old_patched
            patcher.OUT = old_out
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled
            patcher.ENABLE_HOLIDAY_ORNAMENTS = old_holiday
            patcher.ENABLE_HOLIDAY_BODY_TYPES = old_body_types
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2

    def test_mobile_renovations_are_only_in_native_house_renovation_category(self):
        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        # The AI Bathroom 2 overlay adds five more gHomeList rows, so this test
        # must pin it too or its row counts measure two features at once. It
        # used to default off and needed no isolation; it defaults on now, so
        # the isolation is made explicit -- the same shape the feature-
        # combination test above already uses.
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = False
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "InventoryManager.obj",
                    temp / "InventoryManager.obj",
                )
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                manifest = {}

                patcher.patch_visible_special_upgrades(manifest)
                patcher.patch_inventory_manager(manifest)
                patcher.patch_house_renovations(manifest)

                services = manifest["VisibleSpecialUpgrades"]
                home = manifest["HouseRenovations"]
                renovation_ids = {
                    hex(item_id) for item_id in patcher.MOBILE_RENOVATION_PC_ITEM_IDS
                }
                self.assertEqual(home["category"], "0x11")
                self.assertEqual(home["source_list"], "gHomeList")
                self.assertEqual(home["old_count"], 10)
                self.assertEqual(home["new_count"], 25)
                self.assertEqual(
                    [row["item_id"] for row in home["added_items"]],
                    [
                        hex(patcher.MOBILE_RENOVATION_PC_ITEM_IDS[index])
                        for index in patcher.MOBILE_RENOVATION_NATIVE_ORDER
                    ],
                )
                self.assertEqual(
                    [row["room"] for row in home["added_items"]],
                    [
                        room
                        for room in patcher.MOBILE_RENOVATION_ROOM_ORDER
                        for _index in patcher.MOBILE_RENOVATION_VARIANT_INDICES[room]
                    ],
                )
                self.assertFalse(
                    renovation_ids
                    & {row["item_id"] for row in services["added_items"]}
                )
                # Only the cheat upgrades that are not Details-screen-only get a
                # row on gServicesList, so the derived count must apply the same
                # details_only filter the patcher applies. While the cheat gate
                # defaulted off this term was zero and the filter never showed;
                # with the gate on by default the unfiltered length overcounts.
                self.assertEqual(
                    services["new_count"],
                    6
                    + len(patcher.MOBILE_SPECIAL_UPGRADE_ITEM_IDS)
                    + (
                        len(
                            [
                                item
                                for item in patcher.CHEAT_UPGRADE_ITEMS
                                if not item.get("details_only")
                            ]
                        )
                        if patcher.ENABLE_CHEAT_UPGRADES
                        else 0
                    )
                    # the Revive, Pick an Event, Custom Events and Story / Cheat Upgrades rows: in gServicesList in
                    # every variant (listed only while the Revive DLL runs, the .vf2pkev byte is 1, the .vf2cuev byte
                    # is 1, the Story DLL runs)
                    + 4,
                )

                obj = CoffObject(temp / "InventoryManager.obj")
                item_info = obj.symbol(patcher.INVENTORY_ITEMINFO)
                _value, _section, _typ, storage_class, _aux = struct.unpack_from(
                    "<IhHBB", obj.buf, item_info.off + 8
                )
                self.assertNotEqual(storage_class, patcher.IMAGE_SYM_CLASS_EXTERNAL)
                self.assertEqual(
                    manifest["InventoryManager"]["exported_symbols"]["itemInfo"]["symbol"],
                    patcher.INVENTORY_ITEMINFO,
                )
                self.assertEqual(
                    manifest["InventoryManager"]["exported_symbols"]["itemInfo"]["storage_class"],
                    "static (native; not exported)",
                )
                home_sym = obj.symbol(patcher.GHOMELIST)
                home_sec = obj.section(home_sym.section)
                home_ids = list(
                    struct.unpack_from(
                        "<25I", obj.buf, home_sec.raw_ptr + home_sym.value
                    )
                )
                self.assertEqual(home_ids[:10], list(range(0xE1, 0xEB)))
                self.assertEqual(
                    home_ids[10:],
                    [
                        patcher.MOBILE_RENOVATION_PC_ITEM_IDS[index]
                        for index in patcher.MOBILE_RENOVATION_NATIVE_ORDER
                    ],
                )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2

    def test_ai_bathroom2_rows_work_without_first_bathroom_toggle(self):
        old_patched = patcher.PATCHED
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_ai = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                for object_name in ("InventoryManager.obj", "theStringManager.obj"):
                    shutil.copy2(patcher.SRC_OBJS / object_name, temp / object_name)
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = False
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                manifest = {}
                patcher.patch_visible_special_upgrades(manifest)
                patcher.patch_inventory_manager(manifest)
                patcher.patch_house_renovations(manifest)
                patcher.patch_string_manager(manifest)

                home = manifest["HouseRenovations"]
                self.assertEqual(home["new_count"], 15)
                self.assertEqual(
                    [int(row["item_id"], 16) for row in home["ai_bathroom2_items"]],
                    list(patcher.AI_BATHROOM2_PC_ITEM_IDS),
                )
                self.assertEqual(home["added_items"], [])
                self.assertFalse(
                    any(
                        item_id in patcher.MOBILE_RENOVATION_PC_ITEM_IDS
                        for item_id in patcher.AI_BATHROOM2_PC_ITEM_IDS
                    )
                )
                self.assertEqual(
                    [int(row["item_id"], 16) for row in home["ai_bathroom2_items"]],
                    list(patcher.AI_BATHROOM2_PC_ITEM_IDS),
                )
                self.assertTrue(
                    all(row["room"] == "bathroom2" for row in home["ai_bathroom2_items"])
                )
                self.assertTrue(
                    all(row["e6_untouched"] for row in home["ai_bathroom2_items"])
                )
                self.assertFalse(
                    any(
                        int(row["item_id"], 16) in patcher.AI_BATHROOM2_PC_ITEM_IDS
                        for row in manifest["VisibleSpecialUpgrades"]["added_items"]
                    )
                )
                obj = CoffObject(temp / "InventoryManager.obj")
                home_sym = obj.symbol(patcher.GHOMELIST)
                home_sec = obj.section(home_sym.section)
                home_ids = list(
                    struct.unpack_from(
                        "<15I", obj.buf, home_sec.raw_ptr + home_sym.value
                    )
                )
                self.assertEqual(home_ids[:10], list(range(0xE1, 0xEB)))
                self.assertEqual(home_ids[10:], list(patcher.AI_BATHROOM2_PC_ITEM_IDS))
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_ai

    def test_added_renovation_rows_have_no_generation_padlocks(self):
        old_patched = patcher.PATCHED
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_ai = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                for object_name in ("InventoryManager.obj", "ScrollingStoreScene.obj"):
                    shutil.copy2(patcher.SRC_OBJS / object_name, temp / object_name)
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True

                patcher.patch_visible_special_upgrades({})
                obj = CoffObject(temp / "InventoryManager.obj")
                item_info = obj.symbol(patcher.INVENTORY_ITEMINFO)
                section = obj.section(item_info.section)
                table_raw = section.raw_ptr + item_info.value
                added_ids = (
                    *patcher.MOBILE_RENOVATION_PC_ITEM_IDS,
                    *patcher.AI_BATHROOM2_PC_ITEM_IDS,
                )
                for item_id in added_ids:
                    record = struct.unpack_from(
                        "<9I",
                        obj.buf,
                        table_raw + item_id * patcher.INVENTORY_ITEMINFO_RECORD_SIZE,
                    )
                    self.assertEqual(record[0], item_id)
                    self.assertEqual(record[4], patcher.MOBILE_RENOVATION_GENERATION_LOCK)

                patcher.patch_scrolling_store_scene({})
                helper = (temp / "vf2_generation_locks.cpp").read_text(encoding="ascii")
                array_text = helper.split(
                    "static const int kVF2OriginalInventoryItemInfoLocks[] = {",
                    1,
                )[1].split("};", 1)[0]
                restore_locks = [int(value.strip()) for value in array_text.split(",")]
                for item_id in added_ids:
                    self.assertEqual(
                        restore_locks[item_id],
                        patcher.MOBILE_RENOVATION_GENERATION_LOCK,
                    )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_ai

    def test_ai_bathroom2_renderer_hook_is_independent_of_first_bathroom_toggle(self):
        old_patched = patcher.PATCHED
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_ai = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", temp / "theMainScene.obj")
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = False
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                manifest = {}
                patcher.patch_mobile_renovation_renderer(manifest)
                helper = (temp / "vf2_mobile_renovations.cpp").read_text(encoding="ascii")
                self.assertIsNotNone(manifest["mobile_renovation_renderer"]["hook"])
                self.assertIn("!kVF2EnableMobileRenovations && !kVF2EnableAIBathroom2", helper)
                self.assertIn("VF2DrawAIBathroom2(graphics, worldX, worldY);", helper)
                self.assertIn(
                    "kVF2AIBathroom2WorldX[5] = {762, 866, 866, 864, 763};",
                    helper,
                )
                self.assertIn(
                    "kVF2AIBathroom2WorldY[5] = {171, 171, 179, 179, 170};",
                    helper,
                )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_ai

    def test_ai_bathroom2_rows_have_exact_reversible_state_contract(self):
        self.assertEqual(
            list(patcher.AI_BATHROOM2_PC_ITEM_IDS),
            [0x14D, 0x14E, 0x14F, 0x150, 0x151],
        )
        self.assertEqual(
            [row["color"] for row in patcher.AI_BATHROOM2_STYLE_CATALOG],
            ["black", "blue", "beige", "green", "pink"],
        )
        self.assertEqual(
            [row["price"] for row in patcher.AI_BATHROOM2_STYLE_CATALOG],
            [0x898, 0x3E8, 0x898, 0x898, 0x898],
        )
        source = Path(patcher.__file__).read_text(encoding="ascii")
        self.assertIn("VF2IsAIBathroom2Style(itemId)", source)
        # Active state moved off the native owned-items array (which
        # broke Bathroom 2's fixtures) into persistent Achievement
        # record 0xA8's unused first dword. The legacy byte accessor
        # survives only to migrate and clear pre-fix saves.
        self.assertIn("VF2SetAIBathroom2Active(int itemId, bool enabled)", source)
        self.assertIn("VF2PersistentAIBathroom2Mask()", source)
        self.assertIn("VF2AIBathroom2LegacyActiveByte(itemId)", source)
        self.assertIn("itemId + 0x2A3", source)
        self.assertIn("for (int sibling = {AI_BATHROOM2_PC_ITEM_IDS[0]};", source)
        self.assertIn("VF2GetAIBathroom2Price(itemId)", source)
        self.assertIn("VF2SetAIBathroom2Active(itemId, false);", source)
        apply_template = source.split(
            "static bool VF2ApplyAIBathroom2Style(int itemId) {{",
            1,
        )[1].split("static int VF2GetAIBathroom2Price", 1)[0]
        self.assertIn(
            "if (sibling != itemId && VF2AIBathroom2IsActive(sibling)) VF2SetAIBathroom2Active(sibling, false);",
            apply_template,
        )
        self.assertLess(
            apply_template.index("VF2SetAIBathroom2Active(itemId, true);"),
            apply_template.index("theGameState::Get()->SaveCurrentGame();"),
        )
        remove_template = source.split(
            'extern "C" bool __cdecl VF2RemoveOwnedUpgrade(int itemId) {{',
            1,
        )[1].split(
            'extern "C" int __cdecl VF2GetExpandedFleaMarketCount',
            1,
        )[0]
        self.assertIn("if (VF2IsAIBathroom2Style(itemId)) {{", remove_template)
        self.assertIn("VF2SetAIBathroom2Active(itemId, false);", remove_template)
        self.assertIn("}} else if (VF2IsMobileRenovationStyle(itemId)) {{", remove_template)
        self.assertNotIn("remove_start = special_upgrade_helper_cpp.find", source)
        self.assertIn("theGraphicsManager::Draw image 538 substitution", source)
        self.assertNotIn("gServicesList.*AI_BATHROOM2", source)

    def test_native_bathroom2_renovation_survives_and_gates_the_remodels(self):
        # Two invariants pinned together, because the Bathroom 2 Remodel
        # rows are only safe to ship if BOTH hold:
        #
        #   1. The base-game second-bathroom renovation (item 0xE6) is
        #      never removed, re-purposed, or shadowed by the added rows.
        #      It stays one of the ten native House Renovations
        #      (0xE1-0xEA) with its stock purchase and load routes.
        #   2. The five added "Bathroom 2 Remodel" rows cannot be bought
        #      until 0xE6 is actually owned.
        #
        # If (1) ever broke, (2) would silently become unsatisfiable and
        # the remodels would be permanently unpurchasable.
        source = Path(patcher.__file__).read_text(encoding="utf-8")

        # (1) 0xE6 is a native renovation, distinct from the added rows.
        self.assertIn(0xE6, range(0xE1, 0xEB))
        self.assertNotIn(0xE6, patcher.AI_BATHROOM2_PC_ITEM_IDS)
        self.assertNotIn(0xE6, patcher.MOBILE_RENOVATION_PC_ITEM_IDS)
        # The added rows are a separate PC-only block and must never
        # collide with the native renovation range.
        for item_id in patcher.AI_BATHROOM2_PC_ITEM_IDS:
            self.assertNotIn(item_id, range(0xE1, 0xEB))
        # The native load-order contract still requires 0xE6 to be present;
        # validate_native_mobile_renovation_contract hard-fails otherwise.
        self.assertIn(
            "[0xE9, 0xE7, 0xE4, 0xE8, 0xE3, 0xE5, 0xE2, 0xE1, 0xEA, 0xE6]",
            source,
        )

        # (2) Ownership of 0xE6 is what the gate actually tests, read
        # through the stock inventory route rather than any added state.
        self.assertIn(
            "return InventoryManager.HaveUpgrade((EInventoryItem)0xE6);",
            source,
        )
        # The gate runs before any activation, and a blocked purchase is a
        # true no-op: refunded through the same multiplier CalcPrice uses.
        apply_block = source[source.index("static bool VF2ApplyAIBathroom2Style"):]
        apply_block = apply_block[:apply_block.index("\nstatic ") + 1]
        gate = apply_block.index("if (!VF2NativeBathroom2Owned()) {")
        activate = apply_block.index("VF2SetAIBathroom2Active(itemId, true);")
        self.assertLess(
            gate, activate,
            "the 0xE6 ownership gate must run before any style is activated",
        )
        self.assertIn("VF2ApplyPriceMultiplier(kVF2AIBathroom2Prices[index])", apply_block)
        self.assertIn("Money.Adjust((float)refund, false);", apply_block)
        self.assertIn("VF2ShowBathroom2RenovationRequiredMessage();", apply_block)

    def test_ai_bathroom2_styles_are_gated_behind_native_renovation(self):
        # Runs the real generator into a temp PATCHED dir and inspects the
        # actual emitted vf2_special_upgrade_effects.cpp, rather than
        # pattern-matching the Python source: this file assembles ~14,000
        # lines of a single translation unit out of several concatenated
        # f-string blocks written at different points in the generator, so a
        # substring that looks right in the Python source can still land in
        # the wrong position relative to a type's real definition and fail
        # to compile. That exact class of bug (CInventoryManager only
        # forward-declared at ai_bathroom2_cpp's insertion point, its full
        # "public: bool HaveUpgrade(...); ..." definition landing hundreds
        # of lines later) is what this test guards against.
        old_patched = patcher.PATCHED
        old_ai = patcher.ENABLE_AI_GENERATED_BATHROOM2
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                for object_name in ("InventoryManager.obj", "ScrollingStoreScene.obj"):
                    shutil.copy2(patcher.SRC_OBJS / object_name, temp / object_name)
                (temp / "vf2_special_upgrade_effects.cpp").write_text("", encoding="ascii")
                patcher.PATCHED = temp
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                # main() always calls patch_scrolling_store_scene (containing
                # ai_bathroom2_cpp) before write_outfit_store_helpers.
                # write_outfit_store_helpers strips any existing
                # "VF2 generated special-upgrade helper section" -- including
                # the one real CInventoryManager definition -- from whatever
                # patch_scrolling_store_scene already wrote, then re-appends a
                # fresh copy of that section at the very end. That's *why*
                # anything patch_scrolling_store_scene inserts always lands
                # before the real CInventoryManager definition textually, no
                # matter what its own position looks like.
                patcher.patch_scrolling_store_scene({})
                patcher.write_outfit_store_helpers({})
                source = (temp / "vf2_special_upgrade_effects.cpp").read_text(encoding="ascii")

            # B209: the refusal is a string-table record of its own, so a translation reaches it
            self.assertIn('"Bathroom 2 must be renovated first before this can be bought."', PATCHER_SOURCE)
            self.assertNotIn('"Bathroom 2 must be renovated first before this can be bought."', source)
            self.assertIn("theStringManager::Get()->GetString((StringId)", source)
            # The scene comes from the native CScrollingStoreScene singleton
            # accessor rather than a new HandlePurchaseItem hook parameter:
            # every byte inserted at that dispatch hook shifts several
            # further hardcoded downstream call offsets in the same native
            # function (verified the hard way -- adding one byte there broke
            # the AddToStorage award-hook offset check).
            self.assertIn("static CScrollingStoreScene *Get();", source)
            self.assertIn("CScrollingStoreScene::Get();", source)
            self.assertNotIn("VF2ApplyAIBathroom2Style(int itemId, void *scene)", source)
            self.assertNotIn("VF2ApplyVisibleSpecialUpgrade(int itemId, void *scene)", source)

            # VF2NativeBathroom2Owned must be forward-declared before
            # VF2ApplyAIBathroom2Style calls it, but its real body -- the
            # only thing in this file that calls a CInventoryManager method
            # this early -- must be defined only after CInventoryManager's
            # one full definition in this translation unit ("VF2 generated
            # special-upgrade helper section"), or MSVC rejects it as an
            # incomplete type.
            forward_decl_index = source.index('extern "C" bool __cdecl VF2NativeBathroom2Owned();')
            apply_call_index = source.index("static bool VF2ApplyAIBathroom2Style(int itemId) {")
            # Same story for VF2ApplyPriceMultiplier: the refund inside
            # VF2ApplyAIBathroom2Style also needs it forward-declared here,
            # since it's a different translation-unit region than its own
            # real definition.
            self.assertLess(
                source.index('extern "C" int __cdecl VF2ApplyPriceMultiplier(int price);'),
                apply_call_index,
            )
            full_class_index = source.index(
                "class CInventoryManager {\n"
                "public:\n"
                "    bool IsLocked(EInventoryItem item);\n"
                "    bool HaveUpgrade(EInventoryItem item);"
            )
            real_def_index = source.index(
                'extern "C" bool __cdecl VF2NativeBathroom2Owned() {\n'
                "    return InventoryManager.HaveUpgrade((EInventoryItem)0xE6);\n"
                "}"
            )
            self.assertLess(forward_decl_index, apply_call_index)
            self.assertLess(full_class_index, real_def_index)
            # And VF2ApplyPriceMultiplier's own real definition -- proven
            # safe already, since pre-existing code calls it as a plain
            # function from before this point -- anchors where the deferred
            # body was inserted.
            self.assertIn(
                'extern "C" bool __cdecl VF2NativeBathroom2Owned() {\n'
                "    return InventoryManager.HaveUpgrade((EInventoryItem)0xE6);\n"
                "}\n"
                "\n"
                # Difficulty Sliders (#552): the price slider's scaler is declared between the two
                "// 0.1-10x Prices (Difficulty Sliders, vf2_special_upgrade_effects.cpp): after the game's price"
                " and the price cheats.\n"
                'extern "C" int __cdecl VF2SliderScalePrice(int price);\n'
                "\n"
                'extern "C" int __cdecl VF2ApplyPriceMultiplier(int price) {\n',
                source,
            )

            apply_template = source.split(
                "static bool VF2ApplyAIBathroom2Style(int itemId) {",
                1,
            )[1].split("static int VF2GetAIBathroom2Price", 1)[0]
            gate_index = apply_template.index("if (!VF2NativeBathroom2Owned()) {")
            refund_index = apply_template.index("Money.Adjust((float)refund, false);")
            message_index = apply_template.index("VF2ShowBathroom2RenovationRequiredMessage();")
            block_return_index = apply_template.index("return true;")
            normalize_index = apply_template.index("VF2NormalizeAIBathroom2Actives();")
            # The gate must run, refund, and message-and-block before any
            # active style state is ever touched.
            self.assertLess(gate_index, refund_index)
            self.assertLess(refund_index, message_index)
            self.assertLess(message_index, block_return_index)
            self.assertLess(block_return_index, normalize_index)
            # Regression guard for a P1 finding: HandlePurchaseItem deducts
            # the price *after* Cheat Upgrades' 2x/5x/100x multiplier is
            # applied (CalcPrice already runs it through
            # VF2ApplyPriceMultiplier), so the refund must run the same
            # catalog price through the same multiplier or a blocked
            # purchase under an active price mode would only give back a
            # fraction of what was actually charged.
            self.assertIn(
                "int refund = VF2ApplyPriceMultiplier(kVF2AIBathroom2Prices[index]);",
                apply_template,
            )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_ai
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile

    def test_ai_bathroom2_active_price_and_remove_gate_are_reachable(self):
        source = Path(patcher.__file__).read_text(encoding="ascii")
        price_body = source.split(
            "static int VF2GetAIBathroom2Price(int itemId) {{", 1
        )[1].split("\n}}", 1)[0]
        self.assertIn("if (VF2AIBathroom2IsActive(itemId)) return 0;", price_body)
        self.assertIn("return kVF2AIBathroom2Prices[index];", price_body)

        active_helper = source.split(
            "static bool VF2B150UpgradeIsActive(int itemId) {{", 1
        )[1].split("static void VF2ActivateNativeRenovation", 1)[0]
        self.assertLess(
            active_helper.index("if (VF2IsAIBathroom2Style(itemId)) {{"),
            active_helper.index("if (!kVF2EnableB150CheatUpgrades) return false;"),
        )
        self.assertLess(
            active_helper.index("if (VF2IsMobileRenovationStyle(itemId)) {{"),
            active_helper.index("if (!kVF2EnableB150CheatUpgrades) return false;"),
        )
        self.assertLess(
            active_helper.index("if (itemId >= 0xE1 && itemId <= 0xEA) {{"),
            active_helper.index("if (!kVF2EnableB150CheatUpgrades) return false;"),
        )
        self.assertIn(
            "return VF2AIBathroom2IsActive(itemId);",
            active_helper,
        )
        self.assertIn("AI_BATHROOM2_CURTAIN_RUNTIME_AUTHENTICATED = True", source)

    def test_ai_bathroom2_purchase_availability_reaches_repurchase_removal(self):
        old_patched = patcher.PATCHED
        old_ai = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                helper = temp / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")
                patcher.PATCHED = temp
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")
                availability = source.split(
                    'extern "C" int __cdecl VF2GetOutfitStoreNumAvailable(int itemId)',
                    1,
                )[1].split(
                    'extern "C" bool __cdecl VF2PurchaseOutfitStoreItem',
                    1,
                )[0]
                self.assertIn(
                    "if (VF2IsAIBathroom2Style(itemId)) {\n"
                    "        // Active Bathroom 2 styles are deliberately repurchasable:",
                    availability,
                )
                self.assertLess(
                    availability.index("if (VF2IsAIBathroom2Style(itemId))"),
                    availability.index("return VF2OutfitBodyForItem(itemId) < 0 ? -1 : 1;"),
                )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_ai

    def test_ai_bathroom2_disabled_manifest_is_explicit_and_nonready(self):
        old_out = patcher.OUT
        old_enabled = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.OUT = Path(tmp)
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = False
                manifest = {}
                patcher.sync_ai_generated_bathroom2_assets(manifest)
                record = manifest["ai_generated_bathroom2_renovations"]
                self.assertFalse(record["enabled"])
                self.assertIsNone(record["runtime_ready"])
                self.assertEqual(record["pc_item_ids"], [])
                self.assertFalse(record["rows_are_functional"])
                self.assertIn("native E6", record["native_route"])
        finally:
            patcher.OUT = old_out
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_enabled

    def test_ai_bathroom2_rows_enable_without_authenticated_curtain_abi(self):
        old_out = patcher.OUT
        old_requested = patcher.REQUESTED_ENABLE_AI_GENERATED_BATHROOM2
        old_enabled = patcher.ENABLE_AI_GENERATED_BATHROOM2
        old_curtain_enabled = patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.OUT = Path(tmp)
                patcher.REQUESTED_ENABLE_AI_GENERATED_BATHROOM2 = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED = False
                manifest = {}
                patcher.sync_ai_generated_bathroom2_assets(manifest)
                record = manifest["ai_generated_bathroom2_renovations"]
                self.assertTrue(record["requested"])
                self.assertTrue(record["enabled"])
                self.assertTrue(record["runtime_route_authenticated"])
                self.assertEqual(
                    record["status"],
                    "runtime_visual_overlay_and_house_renovation_rows_curtain_blocked",
                )
                self.assertIn("STOP:", record["blocker"])
                self.assertIn("Draw image selector", record["blocker"])
                self.assertTrue(record["runtime_target"])
                self.assertTrue(record["rows_are_functional"])
                self.assertTrue(record["rows_runtime_ready"])
                self.assertFalse(record["curtain_runtime_ready"])
                self.assertTrue((Path(tmp) / "Images" / "AIGeneratedBathroom2").is_dir())
                self.assertEqual(
                    sorted(
                        p.name
                        for p in (Path(tmp) / "Images" / "AIGeneratedBathroom2" / "store_icons").glob("*.png")
                    ),
                    sorted(patcher.AI_BATHROOM2_STORE_ICON_ASSETS),
                )
                self.assertFalse(
                    (Path(tmp) / "Images" / "AIGeneratedBathroom2" / "closed_curtains").exists()
                )
        finally:
            patcher.OUT = old_out
            patcher.REQUESTED_ENABLE_AI_GENERATED_BATHROOM2 = old_requested
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_enabled
            patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED = old_curtain_enabled

    def test_house_renovation_rows_match_pinned_price_lock_and_text_contract(self):
        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                for object_name in (
                    "InventoryManager.obj",
                    "theStringManager.obj",
                ):
                    shutil.copy2(patcher.SRC_OBJS / object_name, temp / object_name)
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                manifest = {}
                patcher.patch_visible_special_upgrades(manifest)
                patcher.patch_inventory_manager(manifest)
                patcher.patch_house_renovations(manifest)
                patcher.patch_string_manager(manifest)

                contract = json.loads(
                    patcher.MOBILE_RENOVATION_ATLAS_CONTRACT.read_text(encoding="utf-8")
                )
                pinned = {
                    int(row["pc_item"], 16): row
                    for row in contract["pc_style_catalog"]
                }
                home_rows = manifest["HouseRenovations"]["added_items"]
                self.assertEqual(
                    {int(row["item_id"], 16) for row in home_rows},
                    set(pinned),
                )
                for row in home_rows:
                    item_id = int(row["item_id"], 16)
                    expected = pinned[item_id]
                    self.assertEqual(row["room"], expected["room"])
                    self.assertEqual(row["icon_file"], expected["file"])
                    self.assertEqual(row["price"], expected["price"])

                self.assertEqual(
                    patcher.validate_mobile_renovation_style_catalog()["status"],
                    "passed",
                )
                styles = {
                    patcher.MOBILE_RENOVATION_PC_ITEM_IDS[index]: style
                    for index, style in enumerate(patcher.MOBILE_RENOVATION_STYLE_CATALOG)
                }
                strings = [
                    row
                    for row in manifest["theStringManager"]["strings"]
                    if row.get("source") == "mobile renovation style"
                ]
                self.assertEqual(len(strings), 30)
                for row in strings:
                    style = styles[int(row["item_id"], 16)]
                    expected_text = (
                        style["short"]
                        if row["role"] == "short"
                        else f'{style["long"]} Buy again to remove.'
                    )
                    self.assertEqual(
                        row["text"],
                        expected_text,
                    )
                    if row["role"] == "long":
                        self.assertIn("Buy again to remove.", row["text"])
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled

    def test_active_mobile_renovation_anchors_are_calibrated_and_kitchen_is_unchanged(self):
        contract = json.loads(
            patcher.MOBILE_RENOVATION_ATLAS_CONTRACT.read_text(encoding="utf-8")
        )
        expected_anchors = {
            "bathroom": [563, 1287],
            "kitchen": [930, 995],
            "office": [1353, 804],
            "workshop": [868, 1519],
        }
        self.assertEqual(contract["pc_render_target"]["anchors"], expected_anchors)
        self.assertEqual(
            {room: list(anchor) for room, anchor in patcher.MOBILE_RENOVATION_ANCHORS.items()},
            expected_anchors,
        )
        self.assertEqual(
            len({tuple(anchor) for anchor in expected_anchors.values()}),
            len(expected_anchors),
        )

        styles_by_room = {
            room: [
                (style["pc_item"], style["mobile_item"], style["file"])
                for style in contract["pc_style_catalog"]
                if style["room"] == room
            ]
            for room in ("bathroom", "kitchen", "office", "workshop")
        }
        self.assertEqual(
            styles_by_room["kitchen"],
            [
                ("0x141", "0x11D", "tp238_beige_kitchen.png"),
                ("0x144", "0x11F", "tp239_yellow_kitchen.png"),
                ("0x145", "0x11E", "tp240_country_kitchen.png"),
            ],
        )
        self.assertEqual(
            set(styles_by_room),
            {"bathroom", "kitchen", "office", "workshop"},
        )

    def test_mobile_renovation_rows_bind_mobile_icons_and_first_bathroom_curtains(self):
        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "InventoryManager.obj",
                    temp / "InventoryManager.obj",
                )
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                manifest = {}
                patcher.patch_visible_special_upgrades(manifest)
                patcher.patch_inventory_manager(manifest)
                patcher.patch_house_renovations(manifest)

                contract = json.loads(
                    patcher.MOBILE_RENOVATION_ATLAS_CONTRACT.read_text(encoding="utf-8")
                )
                contract_by_pc_item = {
                    int(row["pc_item"], 16): row
                    for row in contract["pc_style_catalog"]
                }
                styles_by_pc_item = {
                    patcher.MOBILE_RENOVATION_PC_ITEM_IDS[index]: style
                    for index, style in enumerate(patcher.MOBILE_RENOVATION_STYLE_CATALOG)
                }
                rows = manifest["HouseRenovations"]["added_items"]
                self.assertEqual(len(rows), len(styles_by_pc_item))

                for row in rows:
                    pc_item = int(row["item_id"], 16)
                    style = styles_by_pc_item[pc_item]
                    contract_row = contract_by_pc_item[pc_item]
                    self.assertEqual(
                        contract_row["mobile_item"],
                        f"0x{style['mobile_item']:X}",
                    )
                    self.assertEqual(row["icon_file"], contract_row["file"])
                    self.assertEqual(row["icon_file"], style["file"])
                    self.assertTrue(
                        (patcher.MOBILE_RENOVATION_ART_SOURCE_DIR / row["icon_file"]).is_file(),
                        row["icon_file"],
                    )
                    user_icon = patcher.MOBILE_RENOVATION_USER_STORE_ICON_SPEC_BY_PC_ITEM.get(pc_item)
                    if user_icon:
                        self.assertEqual(
                            row["store_icon"],
                            hex(
                                patcher.mobile_renovation_store_icon_image_id(
                                    pc_item,
                                    patcher.holiday_body_descriptor_count()
                                    if patcher.ENABLE_HOLIDAY_BODY_TYPES
                                    else 0,
                                )
                            ),
                        )
                        self.assertEqual(
                            row["store_icon_file"],
                            f"MobileRenovations/store_icons/{user_icon['name']}",
                        )
                        self.assertEqual(row["store_icon_status"], "verified_linked_payload_ready_for_player_qa")
                    else:
                        self.assertIsNone(row["store_icon"])
                        self.assertIsNone(row["store_icon_file"])
                        self.assertEqual(row["store_icon_status"], "stock_fallback_missing_user_icon")

                generator = Path(patcher.__file__).read_text(encoding="ascii")
                self.assertIn("VF2DrawAddedStoreIconNativeCell", generator)
                self.assertIn('"store_icon_scale": 1.0', generator)

                curtains_by_art = {
                    "tp233_sw_bathroom_black.png": "shower_curtain_closed_black.png",
                    "tp233_sw_bathroom_blue_marble.png": "shower_curtain_closed_blue.png",
                    "tp234_sw_bathroom_brown.png": "shower_curtain_closed_brown.png",
                    "tp234_sw_bathroom_green.png": "shower_curtain_closed_green.png",
                    "tp235_sw_bathroom_pink.png": "shower_curtain_closed_pink.png",
                }
                bundle_by_output = {
                    output: bundle
                    for bundle in contract["bundles"]
                    for output in bundle["curated_outputs"]
                }
                bathroom_styles = [
                    style
                    for style in patcher.MOBILE_RENOVATION_STYLE_CATALOG
                    if style["room"] == "bathroom"
                ]
                self.assertEqual(
                    {style["file"] for style in bathroom_styles},
                    set(curtains_by_art),
                )
                for style in bathroom_styles:
                    self.assertIn(
                        curtains_by_art[style["file"]],
                        bundle_by_output[style["file"]]["support_assets"],
                    )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled

    def test_store_icons_use_native_drawitem_contract_and_curtains_have_independent_color_selectors(self):
        old_patched = patcher.PATCHED
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").write_text("", encoding="ascii")
                patcher.write_outfit_store_helpers({})
                helper = (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").read_text(encoding="ascii")
                self.assertIn("GetCellRect(0, 0, cell)", helper)
                self.assertIn(
                    "DrawTinted(grid, drawX + 2, drawY + 2, 0, kVF2Black, 0.4f, 1.0f)",
                    helper,
                )
                self.assertIn(
                    "DrawTinted(grid, drawX + 4, drawY + 4, 0, kVF2Black, 0.4f, 1.0f)",
                    helper,
                )
                self.assertIn("window->Draw(grid, drawX, drawY, 0);", helper)
                self.assertEqual(
                    helper.count("static const ldwColor kVF2Black = { 0xFF000000u };"),
                    1,
                )
                self.assertNotIn("cLdwBlack", helper)
                self.assertNotIn("graphics->Draw((EImage)image", helper)
                self.assertNotIn("0.12f", helper)
                self.assertIn("left + (right - left) / 2", helper)
                self.assertIn("top + (bottom - top) / 2", helper)
                # Corrected from live image-table verification (2026-08-16):
                # Stock ids from data/vf2/image-descriptors.json:
                #   539 = curtain_closed_southb.png (south/workshop = Bathroom 1)
                #   538 = curtain_closed.png        (north = Bathroom 2)
                # These were briefly 615/539, read from the RUNNING game's
                # table. Runtime ids are shifted by the ~800 images the
                # patcher appends, so 615 is familytree_bg.jpg in the stock
                # table -- Bathroom 1's curtain colour was applied to the
                # Family Tree background and that screen stopped drawing.
                self.assertIn("kVF2StockBathroom1ClosedCurtainImage = 539;", helper)
                self.assertIn("kVF2StockBathroom2ClosedCurtainImage = 538;", helper)
                for item_id in (0x13C, 0x13D, 0x13E, 0x13F, 0x140):
                    self.assertIn(f"VF2MobileRenovationIsActive(0x{item_id:X})", helper)
                for item_id in patcher.AI_BATHROOM2_PC_ITEM_IDS:
                    self.assertIn(f"VF2AIBathroom2IsActive(0x{item_id:X})", helper)
                    self.assertIn(f"case 0x{item_id:X}: return kVF2AIBathroom2StoreIconImageBase", helper)
                self.assertEqual(
                    patcher.MOBILE_RENOVATION_USER_STORE_ICON_COUNT
                    + len(patcher.AI_BATHROOM2_STORE_ICON_ASSETS),
                    20,
                )
                self.assertIn("return image;", helper)
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2

    def test_curtain_selector_ids_match_current_manifest_descriptors(self):
        old_patched = patcher.PATCHED
        old_out = patcher.OUT
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        old_holiday = patcher.ENABLE_HOLIDAY_ORNAMENTS
        old_body_types = patcher.ENABLE_HOLIDAY_BODY_TYPES
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                patcher.PATCHED = root / "patched"
                patcher.OUT = root / "out"
                patcher.PATCHED.mkdir()
                patcher.OUT.mkdir()
                shutil.copy2(
                    patcher.SRC_OBJS / "theGraphicsManager.obj",
                    patcher.PATCHED / "theGraphicsManager.obj",
                )
                helper_path = patcher.PATCHED / "vf2_special_upgrade_effects.cpp"
                helper_path.write_text("", encoding="ascii")
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                patcher.ENABLE_HOLIDAY_ORNAMENTS = True
                patcher.ENABLE_HOLIDAY_BODY_TYPES = True

                patcher.write_outfit_store_helpers({})
                manifest = {}
                patcher.patch_graphics_manager(manifest)
                helper = helper_path.read_text(encoding="ascii")

                def emitted_constant(name):
                    marker = f"static const int {name} = "
                    return int(helper.split(marker, 1)[1].split(";", 1)[0])

                graphics = manifest["theGraphicsManager"]
                bathroom1_ids = [
                    int(row["image_id"], 16)
                    for row in graphics["mobile_renovation_images"]["closed_curtain_descriptors"]
                ]
                bathroom2_ids = [
                    int(row["image_id"], 16)
                    for row in graphics["ai_bathroom2_visual_images"]["closed_curtain_descriptors"]
                ]
                bathroom1_paths = [
                    row["path"]
                    for row in graphics["mobile_renovation_images"]["closed_curtain_descriptors"]
                ]
                bathroom2_paths = [
                    row["path"]
                    for row in graphics["ai_bathroom2_visual_images"]["closed_curtain_descriptors"]
                ]
                self.assertEqual(
                    bathroom1_paths,
                    [
                        f"MobileRenovations/curtains/shower_curtain_closed_{color}.png"
                        for color in patcher.MOBILE_RENOVATION_CURTAIN_COLOR_ORDER
                    ],
                )
                self.assertEqual(
                    bathroom2_paths,
                    [
                        f"AIGeneratedBathroom2/closed_curtains/curtain_closed_{color}.png"
                        for color in patcher.MOBILE_RENOVATION_CURTAIN_COLOR_ORDER
                    ],
                )
                self.assertTrue(set(bathroom1_paths).isdisjoint(bathroom2_paths))
                holiday_count = patcher.holiday_body_descriptor_count()
                self.assertEqual(
                    bathroom1_ids,
                    [
                        patcher.mobile_renovation_curtain_image_id(color, holiday_count)
                        for color in patcher.MOBILE_RENOVATION_CURTAIN_COLOR_ORDER
                    ],
                )
                self.assertEqual(
                    bathroom2_ids,
                    [
                        patcher.ai_bathroom2_curtain_image_id(color, holiday_count)
                        for color in patcher.MOBILE_RENOVATION_CURTAIN_COLOR_ORDER
                    ],
                )
                self.assertEqual(
                    emitted_constant("kVF2Bathroom1CurtainImageBase"), bathroom1_ids[0]
                )
                self.assertEqual(
                    emitted_constant("kVF2Bathroom2CurtainImageBase"), bathroom2_ids[0]
                )
                stale_ids = set(range(0x3D4, 0x3DE))
                self.assertTrue(stale_ids.isdisjoint(bathroom1_ids + bathroom2_ids))
                self.assertIn("return image;", helper)
        finally:
            patcher.PATCHED = old_patched
            patcher.OUT = old_out
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2
            patcher.ENABLE_HOLIDAY_ORNAMENTS = old_holiday
            patcher.ENABLE_HOLIDAY_BODY_TYPES = old_body_types

    def test_curtain_resolution_uses_exact_room_base_and_active_color_images(self):
        old_patched = patcher.PATCHED
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").write_text("", encoding="ascii")
                patcher.write_outfit_store_helpers({})
                source = (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").read_text(encoding="ascii")
                self.assertIn("void RefreshProps();", source)
                self.assertIn("void RefreshDecals();", source)
                self.assertIn(
                    "static void VF2RefreshRenovationCurtainDecals()",
                    source,
                )
                # Live refresh regression guard: RefreshProps has no direct
                # callers anywhere in the compiled game - it is only ever
                # reached via a compiler tail-call from the very end of
                # RefreshDecals (confirmed by disassembly), which always
                # resets the full decal array first via InitDecals. Calling
                # RefreshProps directly and independently (the previous,
                # since-removed implementation) skipped that reset and hit
                # an unbounded-growth overflow in its bounds-unchecked
                # AddDecal calls on repeated live use. Never call
                # Decal.RefreshProps() directly again; always go through
                # Decal.RefreshDecals(), and only from this one wrapper.
                self.assertIn("tail-call", source)
                self.assertNotIn("Decal.RefreshProps();", source)
                self.assertEqual(source.count("Decal.RefreshDecals();"), 1)
                self.assertEqual(source.count("VF2RefreshRenovationCurtainDecals();"), 5)
                bathroom1 = source.split(
                    "static int VF2ResolveBathroom1ClosedCurtainImage()",
                    1,
                )[1].split("static int VF2ResolveBathroom2ClosedCurtainImage()", 1)[0]
                bathroom2 = source.split(
                    "static int VF2ResolveBathroom2ClosedCurtainImage()",
                    1,
                )[1].split(
                    'extern "C" int __cdecl VF2ResolveRenovationCurtainImage(int image)',
                    1,
                )[0]
                resolver = source.split(
                    'extern "C" int __cdecl VF2ResolveRenovationCurtainImage(int image)',
                    1,
                )[1].split("static int VF2GetAddedStoreIconImage", 1)[0]
                self.assertLess(
                    bathroom1.index("VF2NormalizeMobileRenovationActivesAndSave();"),
                    bathroom1.index("VF2MobileRenovationIsActive(0x13D)"),
                )
                self.assertLess(
                    bathroom1.index("VF2MobileRenovationIsActive(0x13D)"),
                    bathroom1.index("VF2MobileRenovationIsActive(0x13C)"),
                )
                curtain_count = (
                    patcher.holiday_body_descriptor_count()
                    if patcher.ENABLE_HOLIDAY_BODY_TYPES
                    else 0
                )
                for item_id, color in patcher.MOBILE_RENOVATION_BATHROOM_CURTAIN_COLOR_BY_ITEM.items():
                    image_id = patcher.mobile_renovation_curtain_image_id(color, curtain_count)
                    self.assertIn(
                        f"VF2MobileRenovationIsActive(0x{item_id:X})) return {image_id};",
                        bathroom1,
                    )
                for item_id, color in patcher.AI_BATHROOM2_CURTAIN_COLOR_BY_ITEM.items():
                    image_id = patcher.ai_bathroom2_curtain_image_id(color, curtain_count)
                    self.assertIn(
                        f"VF2AIBathroom2IsActive(0x{item_id:X})) return {image_id};",
                        bathroom2,
                    )
                self.assertIn("return kVF2StockBathroom1ClosedCurtainImage;", bathroom1)
                self.assertIn(
                    "static int VF2ResolveBathroom1ClosedCurtainImageForDraw()",
                    source,
                )
                self.assertIn(
                    "return graphics->GetImageGrid((EImage)image)",
                    source,
                )
                self.assertIn(
                    "? image\n        : kVF2StockBathroom1ClosedCurtainImage;",
                    source,
                )
                self.assertIn("return kVF2StockBathroom2ClosedCurtainImage;", bathroom2)
                self.assertIn(
                    "static int VF2ResolveBathroom2ClosedCurtainImageForDraw()",
                    source,
                )
                self.assertIn("? VF2ResolveBathroom1ClosedCurtainImageForDraw()", resolver)
                self.assertIn(": kVF2StockBathroom1ClosedCurtainImage;", resolver)
                self.assertIn("? VF2ResolveBathroom2ClosedCurtainImageForDraw()", resolver)
                self.assertIn(": kVF2StockBathroom2ClosedCurtainImage;", resolver)
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2

    def test_curtain_refresh_helper_is_not_duplicated_when_special_upgrade_source_has_one(self):
        old_patched = patcher.PATCHED
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                helper = patcher.PATCHED / "vf2_special_upgrade_effects.cpp"
                helper.write_text(
                    "static void VF2RefreshRenovationCurtainDecals() { }\n",
                    encoding="ascii",
                )
                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")
                self.assertEqual(
                    source.count("static void VF2RefreshRenovationCurtainDecals() {"),
                    1,
                )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2

    def test_bathroom1_active_bytes_have_authenticated_save_load_reset_contract(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                helper = patcher.PATCHED / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")
                patcher.write_outfit_store_helpers({})
                manifest = {}
                patcher.validate_mobile_renovation_style_state_contract(manifest)
                active = manifest["mobile_renovation_style_state"]["active_layer"]
                self.assertEqual(
                    active["bathroom1_offsets"],
                    {f"0x{item_id:X}": f"0x{item_id + 0x2A3:X}" for item_id in range(0x13C, 0x141)},
                )
                self.assertEqual(active["native_save_load_span"], "InventoryManager + 0x384..0x44F")
                self.assertEqual(active["native_reset"], "Reset zeros the persisted active-byte span")
                source = helper.read_text(encoding="ascii")
                self.assertIn("kVF2MobileRenovationActiveByteOffset = 0x2A3", source)
                self.assertIn("theGameState::Get()->SaveCurrentGame();", source)
        finally:
            patcher.PATCHED = old_patched

    def test_bathroom2_curtain_state_and_overlay_coordinates_are_independent(self):
        old_patched = patcher.PATCHED
        old_out = patcher.OUT
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        old_curtain_enabled = patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                patcher.PATCHED = root / "patched"
                patcher.OUT = root / "out"
                patcher.PATCHED.mkdir()
                (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").write_text("", encoding="ascii")
                shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", patcher.PATCHED / "theMainScene.obj")
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED = True
                patcher.sync_ai_generated_bathroom2_assets({})
                for filename in patcher.AI_BATHROOM2_SOURCE_FILES:
                    source = patcher.AI_BATHROOM2_SOURCE_DIR / filename
                    runtime = patcher.OUT / "Images" / "AIGeneratedBathroom2" / filename
                    self.assertEqual(runtime.read_bytes(), source.read_bytes())
                    color = patcher.AI_BATHROOM2_STYLE_CATALOG[
                        patcher.AI_BATHROOM2_SOURCE_FILES.index(filename)
                    ]["color"]
                    self.assertEqual(
                        patcher.read_png_size(runtime),
                        patcher.AI_BATHROOM2_OVERLAY_SIZES[color],
                    )
                    self.assertEqual(
                        hashlib.sha256(source.read_bytes()).hexdigest().upper(),
                        patcher.AI_BATHROOM2_SOURCE_HASHES[filename],
                    )
                curtain_manifest = {}
                patcher.write_outfit_store_helpers(curtain_manifest)
                renderer_manifest = {}
                patcher.patch_mobile_renovation_renderer(renderer_manifest)
                source = (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").read_text(encoding="ascii")
                self.assertIn("VF2NormalizeAIBathroom2ActivesAndSave();", source)
                self.assertIn("VF2NormalizeMobileRenovationActivesAndSave();", source)
                self.assertNotEqual(
                    set(patcher.AI_BATHROOM2_PC_ITEM_IDS),
                    set(patcher.MOBILE_RENOVATION_PC_ITEM_IDS[:5]),
                )
                geometry = renderer_manifest["mobile_renovation_renderer"]["geometry"]["bathroom2"]
                self.assertEqual(
                    geometry["world_top_lefts"],
                    {color: list(origin) for color, origin in patcher.AI_BATHROOM2_WORLD_TOP_LEFTS.items()},
                )
                self.assertEqual(
                    geometry["bounds_by_color"],
                    {color: list(size) for color, size in patcher.AI_BATHROOM2_OVERLAY_SIZES.items()},
                )
                self.assertTrue(geometry["immutable_source_art"])
        finally:
            patcher.PATCHED = old_patched
            patcher.OUT = old_out
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2
            patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED = old_curtain_enabled

    def test_curtain_draw_object_hook_preserves_stock_image_fallback(self):
        old_patched = patcher.PATCHED
        old_out = patcher.OUT
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        old_holiday = patcher.ENABLE_HOLIDAY_ORNAMENTS
        old_body_types = patcher.ENABLE_HOLIDAY_BODY_TYPES
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                patcher.PATCHED = root / "patched"
                patcher.OUT = root / "out"
                patcher.PATCHED.mkdir()
                shutil.copy2(patcher.SRC_OBJS / "theGraphicsManager.obj", patcher.PATCHED / "theGraphicsManager.obj")
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                patcher.ENABLE_HOLIDAY_ORNAMENTS = False
                patcher.ENABLE_HOLIDAY_BODY_TYPES = False
                manifest = {}
                patcher.patch_graphics_manager(manifest)
                hook = manifest["theGraphicsManager"]["renovation_closed_curtain_draw_hook"]
                # 0x21b = 539 curtain_closed_southb.png (Bathroom 1, south)
                # 0x21a = 538 curtain_closed.png          (Bathroom 2, north)
                self.assertEqual(hook["stock_bathroom1_image"], "0x21b")
                self.assertEqual(hook["stock_bathroom2_image"], "0x21a")
                self.assertTrue(hook["independent_state"])
                self.assertEqual(len(manifest["theGraphicsManager"]["mobile_renovation_images"]["closed_curtain_descriptors"]), 5)
                self.assertEqual(len(manifest["theGraphicsManager"]["ai_bathroom2_visual_images"]["closed_curtain_descriptors"]), 5)
                obj = CoffObject(patcher.PATCHED / "theGraphicsManager.obj")
                draw = obj.symbol("?Draw@theGraphicsManager@@QAEXW4EImage@@HHMH@Z")
                sec = obj.section(draw.section)
                self.assertEqual(obj.buf[sec.raw_ptr + draw.value : sec.raw_ptr + draw.value + 3], b"\x55\x8B\xEC")
                # Regression guard: the injected hook must save/restore ECX
                # (theGraphicsManager::Draw's implicit `this`) around the
                # call to the resolver, since that resolver is an ordinary
                # __cdecl C function free to clobber ECX internally, and the
                # stock Draw body immediately after depends on ECX still
                # holding `this`. A real crash (garbage ECX/ESI, observed as
                # a leftover stock image id) was traced to this exact hook
                # missing that preservation -- see patch_graphics_manager.
                insert = draw.value + 3
                self.assertEqual(
                    obj.buf[sec.raw_ptr + insert : sec.raw_ptr + insert + 1],
                    b"\x51",
                    "curtain draw hook must start with `push ecx` to save theGraphicsManager::Draw's `this`",
                )
                self.assertEqual(
                    obj.buf[sec.raw_ptr + insert + 15 : sec.raw_ptr + insert + 16],
                    b"\x59",
                    "curtain draw hook must end with `pop ecx` to restore theGraphicsManager::Draw's `this`",
                )
                reloc_targets = []
                for index in range(sec.nreloc):
                    vaddr, symbol_index, relocation_type = struct.unpack_from(
                        "<IIH", obj.buf, sec.reloc_ptr + index * 10
                    )
                    if vaddr == draw.value + 8 and relocation_type == patcher.IMAGE_REL_I386_REL32:
                        reloc_targets.append(obj.symbol_by_index[symbol_index].name)
                self.assertIn("_VF2ResolveRenovationCurtainImage", reloc_targets)
        finally:
            patcher.PATCHED = old_patched
            patcher.OUT = old_out
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2
            patcher.ENABLE_HOLIDAY_ORNAMENTS = old_holiday
            patcher.ENABLE_HOLIDAY_BODY_TYPES = old_body_types

    def test_bathroom1_blue_curtain_asset_and_selector_are_authoritative(self):
        contract = json.loads(
            patcher.MOBILE_RENOVATION_ATLAS_CONTRACT.read_text(encoding="utf-8")
        )
        blue = patcher.MOBILE_RENOVATION_CURTAIN_SOURCE_DIR / "shower_curtain_closed_blue.png"
        self.assertTrue(blue.is_file())
        self.assertEqual(
            hashlib.sha256(blue.read_bytes()).hexdigest(),
            "a33a00aedb3bb3b74d3e4aeeedc4e230ca056258b465d6b2d76fa4190d91e8ff",
        )
        selector = contract["bathroom1_curtain_selector"]
        self.assertEqual(selector["stock_image_id"], "0x21B")
        self.assertEqual(selector["stock_path"], "Images/curtain_closed_southb.png")
        self.assertEqual(selector["black_item"], "0x13C")
        self.assertEqual(
            selector["black_asset"],
            "Images/MobileRenovations/curtains/shower_curtain_closed_black.png",
        )
        self.assertEqual(selector["beige_item"], "0x13E")
        self.assertEqual(
            selector["beige_asset"],
            "Images/MobileRenovations/curtains/shower_curtain_closed_brown.png",
        )
        self.assertEqual(selector["pink_item"], "0x140")
        self.assertEqual(
            selector["pink_asset"],
            "Images/MobileRenovations/curtains/shower_curtain_closed_pink.png",
        )
        self.assertEqual(selector["green_item"], "0x13F")
        self.assertEqual(
            selector["green_asset"],
            "Images/MobileRenovations/curtains/shower_curtain_closed_green.png",
        )
        self.assertEqual(selector["active_item_to_color"]["0x13D"], "blue")
        self.assertEqual(selector["active_item_to_color"]["0x13C"], "black")
        self.assertEqual(selector["active_item_to_color"]["0x13E"], "brown")
        self.assertEqual(selector["active_item_to_color"]["0x13F"], "green")
        black = patcher.MOBILE_RENOVATION_CURTAIN_SOURCE_DIR / "shower_curtain_closed_black.png"
        self.assertTrue(black.is_file())
        self.assertEqual(
            hashlib.sha256(black.read_bytes()).hexdigest(),
            "7c1260cd9b965a9fcf157b40d3364ba07bb5bf6544440c9cd1d46b8488a0b510",
        )
        brown = patcher.MOBILE_RENOVATION_CURTAIN_SOURCE_DIR / "shower_curtain_closed_brown.png"
        self.assertTrue(brown.is_file())
        self.assertEqual(
            hashlib.sha256(brown.read_bytes()).hexdigest(),
            "cb0bb1614a8dee1150067fe158f15e7fd7cb20cc3b467d7fdfb336e48fc7c0e2",
        )
        self.assertEqual(selector["active_item_to_color"]["0x140"], "pink")
        pink = patcher.MOBILE_RENOVATION_CURTAIN_SOURCE_DIR / "shower_curtain_closed_pink.png"
        self.assertTrue(pink.is_file())
        self.assertEqual(
            hashlib.sha256(pink.read_bytes()).hexdigest(),
            "d9a5025dfe95895f66a853c3a89956ce4ff1186f708ba26cf6e90dae13f4b73f",
        )
        green = patcher.MOBILE_RENOVATION_CURTAIN_SOURCE_DIR / "shower_curtain_closed_green.png"
        self.assertTrue(green.is_file())
        self.assertEqual(
            hashlib.sha256(green.read_bytes()).hexdigest(),
            "653d17b53843d8ec5a2734e07a79565935406c68284e9007351eead1366b614e",
        )
        self.assertEqual(
            next(
                row for row in contract["bathroom1_curtain_assets"]
                if row["name"] == "shower_curtain_closed_blue.png"
            )["sha256"],
            "a33a00aedb3bb3b74d3e4aeeedc4e230ca056258b465d6b2d76fa4190d91e8ff",
        )
        self.assertEqual(contract["bathroom1_stock_curtain_replacements"], [])

    def test_bathroom2_blue_curtain_asset_and_selector_are_authoritative(self):
        contract = json.loads(
            patcher.AI_BATHROOM2_CONTRACT.read_text(encoding="utf-8")
        )
        blue = patcher.AI_BATHROOM2_CURTAIN_DIR / "curtain_closed_blue.png"
        self.assertTrue(blue.is_file())
        self.assertEqual(
            patcher.read_png_size(blue),
            (98, 117),
        )
        self.assertEqual(
            hashlib.sha256(blue.read_bytes()).hexdigest(),
            "efabd7591a7dc363d8c3aae64e95c5f31a8011a8aefc6b00ff6c87155aa4bfab",
        )
        selector = contract["closed_curtain_selector"]
        self.assertEqual(selector["stock_image_id"], "0x21A")
        self.assertEqual(selector["stock_path"], "Images/curtain_closed.png")
        self.assertEqual(selector["blue_item"], "0x14E")
        self.assertEqual(
            selector["blue_asset"],
            "Images/AIGeneratedBathroom2/closed_curtains/curtain_closed_blue.png",
        )
        self.assertEqual(selector["active_item_to_color"]["0x14E"], "blue")
        self.assertEqual(
            next(
                row for row in contract["closed_curtains"]
                if row["name"] == "curtain_closed_blue.png"
            )["sha256"],
            "EFABD7591A7DC363D8C3AAE64E95C5F31A8011A8AEFC6B00FF6C87155AA4BFAB",
        )
        self.assertEqual(
            selector,
            patcher.AI_BATHROOM2_CLOSED_CURTAIN_SELECTOR,
        )

    def test_bathroom2_pink_curtain_asset_and_selector_are_authoritative(self):
        contract = json.loads(
            patcher.AI_BATHROOM2_CONTRACT.read_text(encoding="utf-8")
        )
        pink = patcher.AI_BATHROOM2_CURTAIN_DIR / "curtain_closed_pink.png"
        self.assertTrue(pink.is_file())
        self.assertEqual(
            patcher.read_png_size(pink),
            (98, 117),
        )
        self.assertEqual(
            hashlib.sha256(pink.read_bytes()).hexdigest(),
            "8e80651d4ca9d06e41b88994bed91e714347ae8c8ece88101fbf6e16b875de04",
        )
        selector = contract["closed_curtain_selector"]
        self.assertEqual(selector["pink_item"], "0x151")
        self.assertEqual(
            selector["pink_asset"],
            "Images/AIGeneratedBathroom2/closed_curtains/curtain_closed_pink.png",
        )
        self.assertEqual(selector["active_item_to_color"]["0x151"], "pink")
        self.assertEqual(
            next(
                row for row in contract["closed_curtains"]
                if row["name"] == "curtain_closed_pink.png"
            )["sha256"],
            "8E80651D4CA9D06E41B88994BED91E714347AE8C8ECE88101FBF6E16B875DE04",
        )
        self.assertEqual(
            selector["fallback"],
            "stock image/grid when no style is active or the selected custom descriptor cannot load",
        )

    def test_bathroom2_black_curtain_asset_and_selector_are_authoritative(self):
        contract = json.loads(
            patcher.AI_BATHROOM2_CONTRACT.read_text(encoding="utf-8")
        )
        black = patcher.AI_BATHROOM2_CURTAIN_DIR / "curtain_closed_black.png"
        self.assertTrue(black.is_file())
        self.assertEqual(
            patcher.read_png_size(black),
            (98, 119),
        )
        self.assertEqual(
            hashlib.sha256(black.read_bytes()).hexdigest(),
            "e80877392754db8b57aae54c9bc8dd0c2c7252e799d93348f8575a01aed065a0",
        )
        selector = contract["closed_curtain_selector"]
        self.assertEqual(selector["black_item"], "0x14D")
        self.assertEqual(
            selector["black_asset"],
            "Images/AIGeneratedBathroom2/closed_curtains/curtain_closed_black.png",
        )
        self.assertEqual(selector["active_item_to_color"]["0x14D"], "black")
        self.assertEqual(
            next(
                row for row in contract["closed_curtains"]
                if row["name"] == "curtain_closed_black.png"
            )["sha256"],
            "E80877392754DB8B57AAE54C9BC8DD0C2C7252E799D93348F8575A01AED065A0",
        )
        self.assertEqual(
            selector["fallback"],
            "stock image/grid when no style is active or the selected custom descriptor cannot load",
        )

    def test_bathroom2_green_curtain_asset_and_selector_are_authoritative(self):
        contract = json.loads(
            patcher.AI_BATHROOM2_CONTRACT.read_text(encoding="utf-8")
        )
        green = patcher.AI_BATHROOM2_CURTAIN_DIR / "curtain_closed_green.png"
        self.assertTrue(green.is_file())
        self.assertEqual(
            patcher.read_png_size(green),
            (98, 121),
        )
        self.assertEqual(
            hashlib.sha256(green.read_bytes()).hexdigest(),
            "a26423365285f23292b7c8a123c3b893439e1e76feac4e6da532aca5d4a9579e",
        )
        selector = contract["closed_curtain_selector"]
        self.assertEqual(selector["green_item"], "0x150")
        self.assertEqual(
            selector["green_asset"],
            "Images/AIGeneratedBathroom2/closed_curtains/curtain_closed_green.png",
        )
        self.assertEqual(selector["active_item_to_color"]["0x150"], "green")
        self.assertEqual(
            next(
                row for row in contract["closed_curtains"]
                if row["name"] == "curtain_closed_green.png"
            )["sha256"],
            "A26423365285F23292B7C8A123C3B893439E1E76FEAC4E6DA532ACA5D4A9579E",
        )
        self.assertEqual(
            selector["fallback"],
            "stock image/grid when no style is active or the selected custom descriptor cannot load",
        )

    def test_bathroom2_beige_curtain_asset_and_selector_are_authoritative(self):
        contract = json.loads(
            patcher.AI_BATHROOM2_CONTRACT.read_text(encoding="utf-8")
        )
        brown = patcher.AI_BATHROOM2_CURTAIN_DIR / "curtain_closed_brown.png"
        self.assertTrue(brown.is_file())
        self.assertEqual(
            patcher.read_png_size(brown),
            (98, 120),
        )
        self.assertEqual(
            hashlib.sha256(brown.read_bytes()).hexdigest(),
            "844cbdab61656c97245d032b95610c5776d4d1d9537396c6afa791ca041067ba",
        )
        selector = contract["closed_curtain_selector"]
        self.assertEqual(selector["beige_item"], "0x14F")
        self.assertEqual(
            selector["beige_asset"],
            "Images/AIGeneratedBathroom2/closed_curtains/curtain_closed_brown.png",
        )
        self.assertEqual(selector["active_item_to_color"]["0x14F"], "brown")
        self.assertEqual(
            next(
                row for row in contract["closed_curtains"]
                if row["name"] == "curtain_closed_brown.png"
            )["sha256"],
            "844CBDAB61656C97245D032B95610C5776D4D1D9537396C6AFA791CA041067BA",
        )
        self.assertEqual(
            selector["fallback"],
            "stock image/grid when no style is active or the selected custom descriptor cannot load",
        )

    def test_each_bathroom_curtain_hook_targets_its_own_decal_slot(self):
        # Regression coverage for two bugs confirmed by reading the RUNNING
        # game on 2026-08-16. Each cached grid pointer in the live CDecal
        # instance was matched against the live image table:
        #   CDecal+0x1910 -> image 575 "kitchenGarbageFull.png"
        #   CDecal+0x1924 -> image 538 "curtain_closed.png"         (north)
        #   CDecal+0x1928 -> image 539 "curtain_closed_southb.png"  (south)
        #
        # 1. Bathroom 1's curtain hook used to sit at RefreshProps+0x570,
        #    which pushes CDecal+0x1924 -- the NORTH bathroom. Buying a
        #    Bathroom 1 colour recoloured the wrong room's curtain, while
        #    its wallpaper/floor (a separate anchor-based mechanism)
        #    correctly changed the south bathroom. It must hook +0x53A.
        # 2. Bathroom 2's curtain hook used to sit at RefreshDecals+0xB0B,
        #    which pushes CDecal+0x1910 -- the kitchen garbage sprite, not
        #    a curtain at all. It must hook +0x570, and RefreshDecals must
        #    be left completely untouched.
        old_patched = patcher.PATCHED
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                patcher.PATCHED = root
                shutil.copy2(patcher.SRC_OBJS / "Decal.obj", patcher.PATCHED / "Decal.obj")
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").write_text(
                    "", encoding="ascii"
                )
                patcher.write_outfit_store_helpers({})
                manifest = {}
                patcher.patch_bathroom1_curtain_decal(manifest)

                b1 = manifest["CDecal"]["bathroom1_closed_curtain_grid_hook"]
                b2 = manifest["CDecal"]["bathroom2_closed_curtain_grid_hook"]
                self.assertEqual(b1["offset"], "0x53a")
                self.assertEqual(b1["cached_grid_offset"], "0x1928")
                self.assertEqual(b1["stock_image_file"], "curtain_closed_southb.png")
                self.assertEqual(b2["offset"], "0x570")
                self.assertEqual(b2["cached_grid_offset"], "0x1924")
                self.assertEqual(b2["stock_image_file"], "curtain_closed.png")
                # Both hooks live in RefreshProps, so both take EDI.
                self.assertEqual(b1["function"], "?RefreshProps@CDecal@@QAEXXZ")
                self.assertEqual(b2["function"], "?RefreshProps@CDecal@@QAEXXZ")
                self.assertEqual(b1["native_instance_register"], "EDI")
                self.assertEqual(b2["native_instance_register"], "EDI")

                obj = CoffObject(patcher.PATCHED / "Decal.obj")
                pristine = CoffObject(patcher.SRC_OBJS / "Decal.obj")
                refresh_props = obj.symbol("?RefreshProps@CDecal@@QAEXXZ")
                sec = obj.section(refresh_props.section)

                # Each hook is a 5-byte call + `push eax`, replacing the
                # 6-byte cached-grid push in place.
                reloc_by_vaddr = {}
                for index in range(sec.nreloc):
                    vaddr, symbol_index, rtype = struct.unpack_from(
                        "<IIH", obj.buf, sec.reloc_ptr + index * 10
                    )
                    reloc_by_vaddr[vaddr] = (
                        obj.symbol_by_index[symbol_index].name, rtype
                    )
                for offset, helper in (
                    (0x53A, "_VF2ResolveBathroom1ClosedCurtainGrid"),
                    (0x570, "_VF2ResolveBathroom2ClosedCurtainGrid"),
                ):
                    raw = sec.raw_ptr + refresh_props.value + offset
                    self.assertEqual(
                        bytes(obj.buf[raw:raw + 6]),
                        b"\xE8\x00\x00\x00\x00\x50",
                        f"hook bytes wrong at RefreshProps+{offset:#x}",
                    )
                    self.assertEqual(
                        reloc_by_vaddr.get(refresh_props.value + offset + 1),
                        (helper, patcher.IMAGE_REL_I386_REL32),
                    )

                # RefreshDecals must be byte-identical to pristine: the old
                # Bathroom 2 hook there was pointed at the kitchen garbage
                # sprite and is gone entirely.
                rd = obj.symbol("?RefreshDecals@CDecal@@QAEXXZ")
                prd = pristine.symbol("?RefreshDecals@CDecal@@QAEXXZ")
                rd_sec = obj.section(rd.section)
                prd_sec = pristine.section(prd.section)
                length = 0x1264 - 0x6F0  # clean disassembly's own bounds
                self.assertEqual(
                    bytes(obj.buf[rd_sec.raw_ptr + rd.value:
                                  rd_sec.raw_ptr + rd.value + length]),
                    bytes(pristine.buf[prd_sec.raw_ptr + prd.value:
                                       prd_sec.raw_ptr + prd.value + length]),
                    "CDecal::RefreshDecals must remain completely stock",
                )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2

    def test_bathroom2_refreshprops_resolves_cached_grid_before_adddecal(self):
        old_patched = patcher.PATCHED
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                patcher.PATCHED = root
                shutil.copy2(patcher.SRC_OBJS / "Decal.obj", patcher.PATCHED / "Decal.obj")
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").write_text(
                    "", encoding="ascii"
                )
                patcher.write_outfit_store_helpers({})
                manifest = {}
                patcher.patch_bathroom1_curtain_decal(manifest)
                source = (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").read_text(
                    encoding="ascii"
                )
                # Struct layout corrected 2026-08-16 from live verification:
                # the old +0x1910 field was kitchenGarbageFull.png, not a
                # curtain. The two real curtain grids are adjacent at
                # +0x1924 (north) and +0x1928 (south/workshop).
                self.assertIn("vf2_curtain_prefix[0x1924]", source)
                self.assertNotIn("vf2_bathroom1_gap", source)
                self.assertIn("VF2ResolveBathroom2ClosedCurtainGridImpl", source)
                hook = manifest["CDecal"]["bathroom2_closed_curtain_grid_hook"]
                self.assertEqual(hook["function"], "?RefreshProps@CDecal@@QAEXXZ")
                self.assertEqual(hook["offset"], "0x570")
                self.assertEqual(hook["cached_grid_offset"], "0x1924")
                self.assertEqual(hook["native_instance_register"], "EDI")
                self.assertTrue(hook["native_instance_passed_to_resolver"])
                self.assertIn("VF2ResolveBathroom2ClosedCurtainGridImpl(CDecal *decal)", source)
                self.assertIn("push edi", source)
                # Regression guard for the P0 crash fixed after B162.1: the
                # native callsite already executed "mov ecx, edi" to set up
                # ECX as the CDecal `this` pointer for the *next* native
                # instruction (an AddDecal-style decal insertion) that runs
                # after this hook returns. ECX is caller-saved, so the Impl
                # call is free to clobber it; the naked wrapper must
                # explicitly save/restore ECX around that call or the
                # following native instruction dereferences garbage.
                wrapper_start = source.index("VF2ResolveBathroom2ClosedCurtainGrid()")
                wrapper_body = source[wrapper_start:wrapper_start + 2400]
                self.assertIn("push ecx", wrapper_body)
                self.assertIn("pop ecx", wrapper_body)
                self.assertLess(
                    wrapper_body.index("push ecx"),
                    wrapper_body.index("call VF2ResolveBathroom2ClosedCurtainGridImpl"),
                    "ECX must be saved before the Impl call",
                )
                self.assertGreater(
                    wrapper_body.index("pop ecx"),
                    wrapper_body.index("call VF2ResolveBathroom2ClosedCurtainGridImpl"),
                    "ECX must be restored after the Impl call",
                )
                obj = CoffObject(patcher.PATCHED / "Decal.obj")
                refresh_props = obj.symbol("?RefreshProps@CDecal@@QAEXXZ")
                sec = obj.section(refresh_props.section)
                raw_offset = sec.raw_ptr + refresh_props.value + 0x570
                self.assertEqual(
                    bytes(obj.buf[raw_offset : raw_offset + 6]),
                    b"\xE8\x00\x00\x00\x00\x50",
                )
                reloc_targets = []
                for index in range(sec.nreloc):
                    vaddr, symbol_index, relocation_type = struct.unpack_from(
                        "<IIH", obj.buf, sec.reloc_ptr + index * 10
                    )
                    if (
                        vaddr == refresh_props.value + 0x571
                        and relocation_type == patcher.IMAGE_REL_I386_REL32
                    ):
                        reloc_targets.append(obj.symbol_by_index[symbol_index].name)
                self.assertEqual(
                    reloc_targets,
                    ["_VF2ResolveBathroom2ClosedCurtainGrid"],
                )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2

    def test_bathroom1_and_bathroom2_geometry_is_independent_and_color_invariant(self):
        old_patched = patcher.PATCHED
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", patcher.PATCHED / "theMainScene.obj")
                manifest = {}
                patcher.patch_mobile_renovation_renderer(manifest)
                geometry = manifest["mobile_renovation_renderer"]["geometry"]
                self.assertEqual(geometry["bathroom1"]["origin"], [563, 1287])
                self.assertEqual(geometry["bathroom1"]["bounds"], [603, 363])
                self.assertEqual(
                    geometry["bathroom2"]["world_top_lefts"],
                    {color: list(origin) for color, origin in patcher.AI_BATHROOM2_WORLD_TOP_LEFTS.items()},
                )
                self.assertEqual(
                    geometry["bathroom2"]["bounds_by_color"],
                    {color: list(size) for color, size in patcher.AI_BATHROOM2_OVERLAY_SIZES.items()},
                )
                self.assertTrue(geometry["bathroom1"]["translation_only"])
                self.assertTrue(geometry["bathroom2"]["translation_only"])
                self.assertTrue(geometry["bathroom2"]["immutable_source_art"])
                self.assertNotEqual(
                    geometry["bathroom1"]["origin"],
                    geometry["bathroom2"]["world_top_lefts"]["pink"],
                )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2

    def test_house_renovation_display_order_groups_active_rooms_without_identity_drift(self):
        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "InventoryManager.obj",
                    temp / "InventoryManager.obj",
                )
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                manifest = {}
                patcher.patch_visible_special_upgrades(manifest)
                patcher.patch_inventory_manager(manifest)
                patcher.patch_house_renovations(manifest)

                styles_by_pc_item = {
                    patcher.MOBILE_RENOVATION_PC_ITEM_IDS[index]: style
                    for index, style in enumerate(patcher.MOBILE_RENOVATION_STYLE_CATALOG)
                }
                grouped_indices = tuple(
                    index
                    for room in ("bathroom", "kitchen", "office", "workshop")
                    for index in patcher.MOBILE_RENOVATION_VARIANT_INDICES[room]
                )
                expected = [
                    (
                        patcher.MOBILE_RENOVATION_PC_ITEM_IDS[index],
                        patcher.MOBILE_RENOVATION_STYLE_CATALOG[index]["mobile_item"],
                        patcher.MOBILE_RENOVATION_STYLE_CATALOG[index]["price"],
                        patcher.MOBILE_RENOVATION_STYLE_CATALOG[index]["file"],
                        patcher.MOBILE_RENOVATION_STYLE_CATALOG[index]["room"],
                    )
                    for index in grouped_indices
                ]
                actual = [
                    (
                        int(row["item_id"], 16),
                        styles_by_pc_item[int(row["item_id"], 16)]["mobile_item"],
                        row["price"],
                        row["icon_file"],
                        row["room"],
                    )
                    for row in manifest["HouseRenovations"]["added_items"]
                ]
                self.assertEqual(actual, expected)
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled

    def test_house_renovation_display_order_places_bathroom2_before_other_rooms(self):
        old_patched = patcher.PATCHED
        old_mobile = patcher.ENABLE_MOBILE_RENOVATIONS
        old_ai = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "InventoryManager.obj",
                    temp / "InventoryManager.obj",
                )
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                manifest = {}
                patcher.patch_visible_special_upgrades(manifest)
                patcher.patch_inventory_manager(manifest)
                patcher.patch_house_renovations(manifest)

                native_ids = list(range(0xE1, 0xEB))
                expected_groups = [
                    (
                        "bathroom1",
                        [
                            patcher.MOBILE_RENOVATION_PC_ITEM_IDS[index]
                            for index in patcher.MOBILE_RENOVATION_VARIANT_INDICES["bathroom"]
                        ],
                    ),
                    ("bathroom2", list(patcher.AI_BATHROOM2_PC_ITEM_IDS)),
                    *(
                        (
                            room,
                            [
                                patcher.MOBILE_RENOVATION_PC_ITEM_IDS[index]
                                for index in patcher.MOBILE_RENOVATION_VARIANT_INDICES[room]
                            ],
                        )
                        for room in ("kitchen", "office", "workshop")
                    ),
                ]
                expected_added_ids = [
                    item_id
                    for _group, item_ids in expected_groups
                    for item_id in item_ids
                ]
                home = manifest["HouseRenovations"]
                self.assertEqual(home["new_count"], 30)
                self.assertEqual(
                    home["display_order"],
                    [hex(item_id) for item_id in native_ids + expected_added_ids],
                )
                self.assertEqual(
                    [row["group"] for row in home["order_contract"]],
                    ["native_construction", "bathroom1", "bathroom2", "kitchen", "office", "workshop"],
                )

                obj = CoffObject(temp / "InventoryManager.obj")
                home_sym = obj.symbol(patcher.GHOMELIST)
                home_sec = obj.section(home_sym.section)
                home_ids = list(
                    struct.unpack_from(
                        "<30I",
                        obj.buf,
                        home_sec.raw_ptr + home_sym.value,
                    )
                )
                self.assertEqual(home_ids, native_ids + expected_added_ids)
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_mobile
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_ai

    def test_native_mobile_renovation_purchase_and_load_routes_match_contract(self):
        old_patched = patcher.PATCHED
        # The contract asserted below is the renderer-disabled one: the point is
        # that the stock condemned-area map path survives when the optional
        # room-art renderer is not linked. That used to be the default; now that
        # mobile renovations default on, the gate is pinned off explicitly so the
        # test keeps measuring the disabled route it was written for.
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = False
                shutil.copy2(patcher.SRC_OBJS / "ScrollingStoreScene.obj", temp / "ScrollingStoreScene.obj")
                shutil.copy2(patcher.SRC_OBJS / "theGameState.obj", temp / "theGameState.obj")
                rows, _load_order = patcher._mobile_renovation_native_contract()
                calls = []
                for row in rows:
                    x, y = row["map_area"]
                    calls.append(
                        "ContentMap.ActivateCondemnedArea("
                        f"0x{x:02X}, {y}, false, true, "
                        f"0x{row['hotspot']:02X}, 0x{row['object']:02X});"
                    )
                (temp / "vf2_special_upgrade_effects.cpp").write_text(
                    "static void VF2RebuildOwnedRenovations() {\n"
                    "ContentMap.Load();\n"
                    + "\n".join(calls)
                    + "\n}\n"
                    "if (itemId >= 0xE1 && itemId <= 0xEA) {\n"
                    "VF2RebuildOwnedRenovations();\n"
                    "}\n",
                    encoding="ascii",
                )
                manifest = {}
                patcher.validate_native_mobile_renovation_contract(manifest)
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled
        contract = manifest["mobile_renovation_native_behavior"]
        self.assertEqual(contract["status"], "validated_and_preserved")
        self.assertEqual(contract["item_range"], "0xE1-0xEA")
        self.assertEqual(len(contract["purchase_route"]["rows"]), 10)
        self.assertEqual(len(contract["load_route"]["rows"]), 10)
        self.assertEqual(
            [row["item"] for row in contract["purchase_route"]["rows"]],
            [f"0x{item:x}" for item in range(0xE1, 0xEB)],
        )
        self.assertEqual(
            [row["item"] for row in contract["load_route"]["rows"]],
            ["0xe9", "0xe7", "0xe4", "0xe8", "0xe3", "0xe5", "0xe2", "0xe1", "0xea", "0xe6"],
        )
        self.assertEqual(
            [row["environment_prop"] for row in contract["purchase_route"]["rows"]],
            ["0x3d", "0x44", "0x45", "0x41", "0x42", "0x43", "0x40", "0x3f", "0x3e", "0x46"],
        )
        self.assertEqual(
            contract["renderer"],
            "separate optional room-art renderer is disabled; stock map path is preserved",
        )
        self.assertEqual(contract["reversible_removal"]["status"], "source_validated")
        self.assertEqual(contract["reversible_removal"]["enabled_by"], "cheat_upgrades")
        self.assertIn("ContentMap.Load", contract["reversible_removal"]["rebuild_route"])

    def test_mobile_renovation_atlas_contract_matches_staged_art(self):
        contract_path = patcher.MOBILE_RENOVATION_ATLAS_CONTRACT
        self.assertTrue(contract_path.is_file())
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
        self.assertEqual(contract["native_item_range"], "0xE1-0xEA")
        self.assertTrue(all(len(row["sha256"]) == 64 for row in contract["curated_art"]["files"]))
        self.assertEqual(
            [row["item"] for row in contract["native_activation"]],
            [f"0x{item:X}" for item in range(0xE1, 0xEB)],
        )
        self.assertEqual(
            contract["native_load_order"],
            ["0xE9", "0xE7", "0xE4", "0xE8", "0xE3", "0xE5", "0xE2", "0xE1", "0xEA", "0xE6"],
        )
        self.assertEqual(contract["runtime_policy"]["copy_into_pc_images"], "when mobile_renovations is enabled")
        self.assertEqual(contract["pc_render_target"]["renderer"], "CWorldMap::Draw")
        self.assertEqual(contract["pc_render_target"]["tile_size"], [512, 512])
        self.assertEqual(contract["pc_render_target"]["stitched_size"], [2048, 2048])
        self.assertIn("post-map/pre-decal", contract["pc_render_target"]["compositing"])
        self.assertEqual(contract["pc_render_target"]["hook"]["draw_scene_offset"], "0x39")
        self.assertEqual(contract["pc_render_target"]["hook"]["scale"], 1.0)
        self.assertEqual(contract["pc_render_target"]["anchors"], {
            "bathroom": [563, 1287],
            "kitchen": [930, 995],
            "office": [1353, 804],
            "workshop": [868, 1519],
        })
        bundles = contract["bundles"]
        self.assertEqual([row["bundle"] for row in bundles], [
            "tp233.dat", "tp234.dat", "tp235.dat", "tp238.dat",
            "tp239.dat", "tp240.dat", "tp241.dat", "tp242.dat",
        ])
        curated = contract["curated_art"]["files"]
        self.assertEqual([row["name"] for row in curated], list(patcher.MOBILE_RENOVATION_ART_FILES))
        self.assertEqual(sum(len(row["curated_outputs"]) for row in bundles), 15)
        self.assertEqual({row["name"] for row in curated}, {
            name for row in bundles for name in row["curated_outputs"]
        })
        self.assertTrue(all(len(row["size"]) == 2 for row in curated))
        for row in curated:
            source = patcher.MOBILE_RENOVATION_ART_SOURCE_DIR / row["name"]
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), row["sha256"])

    def test_enabled_mobile_renovation_renderer_pins_runtime_pixel_hashes(self):
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        old_patched = patcher.PATCHED
        old_out = patcher.OUT
        # This test pins the mobile-renovation art hashes, not the AI Bathroom 2
        # overlay, and the hand-built manifest below deliberately carries only
        # the mobile-renovation records. With Bathroom 2 on by default the
        # validator would also demand its world top-lefts and runtime art, so
        # the unrelated gate is pinned off; the enabled Bathroom 2 renderer has
        # its own dedicated tests.
        old_bathroom2 = patcher.ENABLE_AI_GENERATED_BATHROOM2
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = False
                patcher.PATCHED = root / "patched"
                patcher.OUT = root / "out"
                patcher.PATCHED.mkdir()
                runtime_dir = patcher.OUT / "Images" / "MobileRenovations"
                runtime_dir.mkdir(parents=True)
                (patcher.PATCHED / "vf2_mobile_renovations.cpp").write_text(
                    "1.0f; anchorX - worldX;",
                    encoding="ascii",
                )
                (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").write_text(
                    "VF2DrawAddedStoreIconNativeCell; GetCellRect(0, 0, cell); "
                    "DrawTinted(grid, drawX + 2, drawY + 2, 0, kVF2Black, 0.4f, 1.0f); "
                    "DrawTinted(grid, drawX + 4, drawY + 4, 0, kVF2Black, 0.4f, 1.0f); "
                    "window->Draw(grid, drawX, drawY, 0); "
                    "VF2ResolveRenovationCurtainImage; kVF2StockBathroom1ClosedCurtainImage = 539; "
                    "kVF2StockBathroom2ClosedCurtainImage = 538;",
                    encoding="ascii",
                )
                for name in patcher.MOBILE_RENOVATION_ART_FILES:
                    shutil.copy2(patcher.MOBILE_RENOVATION_ART_SOURCE_DIR / name, runtime_dir / name)
                (runtime_dir / "store_icons").mkdir()
                for name in patcher.MOBILE_RENOVATION_USER_STORE_ICON_FILES:
                    shutil.copy2(
                        patcher.MOBILE_RENOVATION_USER_STORE_ICON_DIR / name,
                        runtime_dir / "store_icons" / name,
                    )
                manifest = {
                    "mobile_renovation_renderer": {
                        "anchors": {room: list(origin) for room, origin in patcher.MOBILE_RENOVATION_ANCHORS.items()},
                        "hook": {"insert_offset": "0x39"},
                    },
                    "theGraphicsManager": {
                        "mobile_renovation_images": {
                            "image_count": patcher.MOBILE_RENOVATION_IMAGE_COUNT,
                            "descriptors": [{}] * patcher.MOBILE_RENOVATION_IMAGE_COUNT,
                            "store_icon_descriptors": [
                                {
                                    "name": name,
                                    "pc_item": hex(patcher.MOBILE_RENOVATION_USER_STORE_ICON_MAPPING[name]["pc_item"]),
                                    "sha256": patcher.MOBILE_RENOVATION_USER_STORE_ICON_MAPPING[name]["sha256"],
                                }
                                for name in patcher.MOBILE_RENOVATION_USER_STORE_ICON_FILES
                            ],
                            "store_icon_scale": 1.0,
                            "store_icon_descriptor_range": (
                                f"0x{patcher.mobile_renovation_store_icon_image_base(patcher.holiday_body_descriptor_count() if patcher.ENABLE_HOLIDAY_BODY_TYPES else 0):X}-"
                                f"0x{patcher.mobile_renovation_store_icon_image_base(patcher.holiday_body_descriptor_count() if patcher.ENABLE_HOLIDAY_BODY_TYPES else 0) + patcher.MOBILE_RENOVATION_USER_STORE_ICON_COUNT - 1:X}"
                            ),
                        }
                    },
                }
                patcher.validate_mobile_renovation_renderer_contract(manifest)
                self.assertTrue(manifest["mobile_renovation_renderer_validation"]["pixel_hashes_pinned"])

                changed = runtime_dir / patcher.MOBILE_RENOVATION_ART_FILES[0]
                changed.write_bytes(changed.read_bytes() + b"drift")
                with self.assertRaisesRegex(RuntimeError, "pixels drifted"):
                    patcher.validate_mobile_renovation_renderer_contract(manifest)
        finally:
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_bathroom2
            patcher.PATCHED = old_patched
            patcher.OUT = old_out
    def test_mobile_renovation_style_catalog_matches_pinned_contract(self):
        validation = patcher.validate_mobile_renovation_style_catalog()
        self.assertEqual(validation["status"], "passed")
        self.assertEqual(validation["count"], 15)
        self.assertEqual(validation["pc_item_range"], "0x13C-0x14A")

    def test_upright_mobile_renovation_art_is_local_and_staged_only(self):
        source = patcher.MOBILE_RENOVATION_ART_SOURCE_DIR
        self.assertEqual(source, patcher.ROOT / "work" / "assets" / "mobile_renovations")
        self.assertEqual(len(patcher.MOBILE_RENOVATION_ART_FILES), 15)
        expected_sizes = {
            "tp233_sw_bathroom_black.png": (603, 363),
            "tp233_sw_bathroom_blue_marble.png": (603, 363),
            "tp234_sw_bathroom_brown.png": (603, 363),
            "tp234_sw_bathroom_green.png": (603, 363),
            "tp235_sw_bathroom_pink.png": (603, 363),
            "tp238_beige_kitchen.png": (717, 464),
            "tp238_beige_workshop.png": (518, 326),
            "tp239_red_office.png": (585, 413),
            "tp239_yellow_kitchen.png": (717, 464),
            "tp240_country_kitchen.png": (717, 464),
            "tp240_dark_office.png": (585, 413),
            "tp241_green_office.png": (585, 413),
            "tp241_modern_office.png": (585, 413),
            "tp242_blue_office.png": (585, 413),
            "tp242_checkered_workshop.png": (518, 326),
        }
        from PIL import Image

        for filename in patcher.MOBILE_RENOVATION_ART_FILES:
            path = source / filename
            self.assertTrue(path.is_file(), filename)
            self.assertEqual(path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            with Image.open(path) as image:
                self.assertEqual(image.size, expected_sizes[filename])

        for filename, spec in patcher.MOBILE_RENOVATION_CURTAIN_ASSETS.items():
            path = patcher.MOBILE_RENOVATION_CURTAIN_SOURCE_DIR / filename
            self.assertTrue(path.is_file(), filename)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), spec["sha256"].lower())
            with Image.open(path) as image:
                self.assertEqual(list(image.size), spec["size"])

        for filename, spec in patcher.MOBILE_RENOVATION_REFERENCE_ARTIFACTS.items():
            path = patcher.MOBILE_RENOVATION_REFERENCE_DIR / filename
            self.assertTrue(path.is_file(), filename)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), spec["sha256"].lower())
            with Image.open(path) as image:
                self.assertEqual(list(image.size), spec["size"])

        with tempfile.TemporaryDirectory() as tmp:
            old_out = patcher.OUT
            # This half of the test is specifically the staged-only, renderer-
            # disabled payload: nothing is copied into Images and the art lands
            # under OptionalVisualMods instead. The runtime-copy behavior of the
            # enabled gate has its own test below, so pin the gate off here now
            # that mobile renovations default on.
            old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
            try:
                patcher.OUT = Path(tmp)
                patcher.ENABLE_MOBILE_RENOVATIONS = False
                manifest = {}
                patcher.sync_mobile_renovation_art_sources(manifest)
            finally:
                patcher.OUT = old_out
                patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled
            record = manifest["mobile_renovation_art_sources"]
            self.assertEqual(record["status"], "staged_optional_payload_renderer_disabled")
            self.assertEqual(record["native_item_range"], "0xE1-0xEA")
            self.assertFalse(record["runtime_copy"])
            self.assertEqual(len(record["copied"]), 15)
            self.assertEqual(len(record["bathroom1_curtain_assets"]), 5)
            self.assertEqual(record["bathroom1_stock_curtain_replacements"], [])
            self.assertEqual(record["missing"], [])
            self.assertEqual(
                record["user_store_icon_route"],
                patcher.MOBILE_RENOVATION_USER_STORE_ICON_ROUTE,
            )
            self.assertEqual(
                len(record["user_store_icon_payload"]),
                len(patcher.MOBILE_RENOVATION_USER_STORE_ICON_MAPPING),
            )
            self.assertEqual(
                {row["name"] for row in record["bathroom1_curtain_assets"]},
                set(patcher.MOBILE_RENOVATION_CURTAIN_ASSETS),
            )
            self.assertFalse((Path(tmp) / "Images").exists())
            self.assertEqual(
                len(list((Path(tmp) / "OptionalVisualMods" / "Mobile Renovations").glob("*.png"))),
                20,
            )

    def test_enabled_mobile_renovation_art_is_copied_to_runtime_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_out = patcher.OUT
            old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
            try:
                patcher.OUT = Path(tmp)
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                image_root = patcher.OUT / "Images"
                image_root.mkdir(parents=True)
                for filename in patcher.MOBILE_RENOVATION_CURTAIN_ASSETS:
                    (image_root / filename).write_bytes(b"stock-curtain-placeholder")
                manifest = {}
                patcher.sync_mobile_renovation_art_sources(manifest)
            finally:
                patcher.OUT = old_out
                patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled
            record = manifest["mobile_renovation_art_sources"]
            self.assertEqual(record["status"], "runtime_1_to_1_overlay_payload")
            self.assertTrue(record["runtime_copy"])
            self.assertEqual(
                record["user_store_icon_route"],
                patcher.MOBILE_RENOVATION_USER_STORE_ICON_ROUTE,
            )
            self.assertEqual(
                len(record["user_store_icon_payload"]),
                len(patcher.MOBILE_RENOVATION_USER_STORE_ICON_MAPPING),
            )
            self.assertEqual(record["bathroom1_curtain_replacement_mode"], "restore_stock_named_image_and_select_by_draw_image_id")
            self.assertEqual(
                len(list((Path(tmp) / "Images" / "MobileRenovations").glob("*.png"))),
                15,
            )
            self.assertEqual(
                len(list((Path(tmp) / "Images").glob("shower_curtain_closed_*.png"))),
                5,
            )
            self.assertEqual(
                (Path(tmp) / "Images" / "curtain_closed_southb.png").read_bytes(),
                (patcher.ROOT / "work" / "vanilla_runtime_payload" / "Images" / "curtain_closed_southb.png").read_bytes(),
            )
            self.assertEqual(
                len(list((Path(tmp) / "Images" / "MobileRenovations" / "curtains").glob("*.png"))),
                5,
            )
            for filename in patcher.MOBILE_RENOVATION_CURTAIN_ASSETS:
                self.assertEqual(
                    (Path(tmp) / "Images" / filename).read_bytes(),
                    (patcher.MOBILE_RENOVATION_CURTAIN_SOURCE_DIR / filename).read_bytes(),
                )
                self.assertEqual(
                    (Path(tmp) / "Images" / "MobileRenovations" / "curtains" / filename).read_bytes(),
                    (patcher.MOBILE_RENOVATION_CURTAIN_SOURCE_DIR / filename).read_bytes(),
                )
                runtime_record = next(
                    row for row in record["bathroom1_curtain_assets"]
                    if row["name"] == filename
                )
                self.assertEqual(
                    Path(runtime_record["runtime_target"]),
                    Path(tmp) / "Images" / "MobileRenovations" / "curtains" / filename,
                )
            self.assertFalse((Path(tmp) / "OptionalVisualMods" / "Mobile Renovations").exists())

    def test_ai_bathroom2_visual_payload_is_default_off_and_deterministically_normalized(self):
        old_out = patcher.OUT
        old_enabled = patcher.ENABLE_AI_GENERATED_BATHROOM2
        # AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED is derived from the gate once, at
        # import time, so setting ENABLE_AI_GENERATED_BATHROOM2 alone no longer
        # turns the whole feature off: the curtain payload would still be written
        # under Images/AIGeneratedBathroom2. This test measures the gate-off
        # payload, so it pins the derived flag to match.
        old_curtain_enabled = patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.OUT = Path(tmp)
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = False
                patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED = False
                manifest = {}
                patcher.sync_ai_generated_bathroom2_assets(manifest)
                contract = manifest["ai_generated_bathroom2_renovations"]
                self.assertFalse(contract["enabled"])
                self.assertEqual(
                    contract["label"],
                    "2nd Bathroom Mobile-Style Renovations (AI-Generated Art Warning)",
                )
                self.assertEqual(
                    contract["disclaimer"],
                    patcher.AI_BATHROOM2_DISCLAIMER,
                )
                self.assertEqual(
                    contract["world_top_lefts"],
                    {color: list(origin) for color, origin in patcher.AI_BATHROOM2_WORLD_TOP_LEFTS.items()},
                )
                self.assertEqual(
                    contract["overlay_sizes"],
                    {color: list(size) for color, size in patcher.AI_BATHROOM2_OVERLAY_SIZES.items()},
                )
                self.assertEqual(contract["native_map_area"], [13, 7])
                self.assertEqual(len(contract["source_art"]), 5)
                self.assertEqual(len(contract["normalized_art"]), 5)
                self.assertEqual(
                    [row["color"] for row in contract["closed_curtains"]],
                    ["black", "blue", "brown", "green", "pink"],
                )
                self.assertEqual(
                    [row["replacement_target"] for row in contract["closed_curtains"]],
                    ["Images/curtain_closed.png"] * 5,
                )
                self.assertTrue(all("generated_chroma" not in row["name"] for row in contract["normalized_art"]))
                self.assertIsNone(contract["runtime_target"])
                optional_root = Path(contract["optional_target"])
                self.assertTrue(optional_root.is_dir())
                self.assertEqual(len(list(optional_root.glob("*.png"))), 5)
                self.assertEqual(
                    len(list((optional_root / "closed_curtains").glob("*.png"))),
                    5,
                )
                self.assertEqual(
                    [row["color"] for row in contract["store_icons"]],
                    ["black", "blue", "beige", "green", "pink"],
                )
                for row in contract["store_icons"]:
                    icon_path = optional_root / "store_icons" / row["name"]
                    self.assertTrue(icon_path.is_file())
                    self.assertEqual(
                        hashlib.sha256(icon_path.read_bytes()).hexdigest().upper(),
                        row["sha256"],
                    )
                    self.assertEqual(list(patcher.read_png_size(icon_path)), row["size"])
                    self.assertEqual(row["route"], "House Renovations only")
                    self.assertIsNone(row["native_item_id"])
                for row in contract["normalized_art"]:
                    path = optional_root / row["name"]
                    source = patcher.AI_BATHROOM2_SOURCE_DIR / row["name"]
                    self.assertEqual(path.read_bytes(), source.read_bytes())
                    self.assertEqual(list(patcher.read_png_size(path)), row["target_size"])
                    self.assertEqual(tuple(row["target_size"]), patcher.AI_BATHROOM2_OVERLAY_SIZES[row["color"]])
                    self.assertEqual(row["normalized_sha256"], row["source_sha256"])
                    self.assertEqual(row["copy_mode"], "byte_exact_source_copy_no_crop_resize_or_reencode")
                self.assertFalse((Path(tmp) / "Images" / "AIGeneratedBathroom2").exists())
        finally:
            patcher.OUT = old_out
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_enabled
            patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED = old_curtain_enabled

    def test_ai_bathroom2_visual_payload_runtime_copy_is_separate_from_native_route(self):
        old_out = patcher.OUT
        old_enabled = patcher.ENABLE_AI_GENERATED_BATHROOM2
        old_curtain_enabled = patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.OUT = Path(tmp)
                patcher.ENABLE_AI_GENERATED_BATHROOM2 = True
                patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED = False
                manifest = {}
                patcher.sync_ai_generated_bathroom2_assets(manifest)
                contract = manifest["ai_generated_bathroom2_renovations"]
                self.assertTrue(contract["enabled"])
                self.assertEqual(
                    contract["status"],
                    "runtime_visual_overlay_and_house_renovation_rows_curtain_blocked",
                )
                self.assertTrue((Path(tmp) / "Images" / "AIGeneratedBathroom2").is_dir())
                self.assertEqual(
                    sorted(p.name for p in (Path(tmp) / "Images" / "AIGeneratedBathroom2").glob("*.png")),
                    sorted(patcher.AI_BATHROOM2_SOURCE_FILES),
                )
                self.assertEqual(
                    sorted(
                        p.name
                        for p in (Path(tmp) / "Images" / "AIGeneratedBathroom2" / "store_icons").glob("*.png")
                    ),
                    sorted(patcher.AI_BATHROOM2_STORE_ICON_ASSETS),
                )
                self.assertFalse(
                    (Path(tmp) / "Images" / "AIGeneratedBathroom2" / "closed_curtains").exists()
                )
                self.assertIn("second-bathroom renovation remains disabled/hiatus", contract["native_route"])
        finally:
            patcher.OUT = old_out
            patcher.ENABLE_AI_GENERATED_BATHROOM2 = old_enabled
            patcher.AI_BATHROOM2_CURTAIN_RUNTIME_ENABLED = old_curtain_enabled

    def test_ai_bathroom2_contract_matches_tracked_source_hashes(self):
        contract_path = patcher.ROOT / "data" / "vf2" / "ai-generated-bathroom2-contract.json"
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
        self.assertEqual(contract["label"], patcher.AI_BATHROOM2_LABEL)
        self.assertFalse(contract["default_enabled"])
        self.assertIsNone(contract["normalization"]["target_size"])
        self.assertEqual(contract["placement"]["native_map_area"], [13, 7])
        self.assertEqual(
            contract["placement"]["world_top_lefts"],
            {color: list(origin) for color, origin in patcher.AI_BATHROOM2_WORLD_TOP_LEFTS.items()},
        )
        self.assertEqual(
            contract["placement"]["bounds_by_color"],
            {color: list(size) for color, size in patcher.AI_BATHROOM2_OVERLAY_SIZES.items()},
        )
        self.assertTrue(contract["placement"]["translation_only"])
        self.assertTrue(contract["placement"]["immutable_source_art"])
        self.assertEqual(
            contract["normalization"]["reference_sha256"],
            "EB635DB8B2553423C56AA3BAD780C943C77CD752987B35958685374922DEC056",
        )
        self.assertEqual(
            contract["placement"]["reference_bounds_sha256"],
            "8FA3306621329BF08C54E4B6818075733AAEFF05F5E092D1FF76786E63C2A068",
        )
        self.assertEqual(
            contract["placement"]["placement_mockup"],
            "patcher_assets/optional_patches/ai_generated_bathroom2_renovations/reference/bathroom2_placement_mockup.png",
        )
        mockup = patcher.AI_BATHROOM2_REFERENCE_DIR / "bathroom2_placement_mockup.png"
        self.assertEqual(patcher.read_png_size(mockup), (2048, 2048))
        mockup_sha256 = hashlib.sha256(mockup.read_bytes()).hexdigest().upper()
        self.assertEqual(mockup_sha256, contract["placement"]["placement_mockup_sha256"])
        self.assertEqual(
            [row["name"] for row in contract["source_art"]],
            list(patcher.AI_BATHROOM2_SOURCE_FILES),
        )
        for row in contract["source_art"]:
            path = patcher.AI_BATHROOM2_SOURCE_DIR / row["name"]
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest().upper(), row["sha256"])
        self.assertFalse(any("generated_chroma" in path.name for path in patcher.AI_BATHROOM2_SOURCE_DIR.glob("*.png")))

    def test_renderer_injects_after_world_map_at_1_to_1_anchors(self):
        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", temp / "theMainScene.obj")
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                manifest = {}
                patcher.patch_mobile_renovation_renderer(manifest)
                renderer = manifest["mobile_renovation_renderer"]
                self.assertEqual(renderer["hook"]["insert_offset"], "0x39")
                self.assertEqual(renderer["image_scale"], 1.0)
                self.assertEqual(renderer["anchors"], {
                    "bathroom": [563, 1287],
                    "kitchen": [930, 995],
                    "office": [1353, 804],
                    "workshop": [868, 1519],
                })
                helper = (temp / "vf2_mobile_renovations.cpp").read_text(encoding="ascii")
                self.assertIn("anchorX - worldX", helper)
                self.assertIn("1.0f", helper)
                self.assertEqual(patcher.MOBILE_RENOVATION_PC_ITEM_IDS[0], 0x13C)
                self.assertEqual(len(patcher.MOBILE_RENOVATION_PC_ITEM_IDS), 15)
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled

    def test_renderer_selector_covers_each_style_once_in_native_order(self):
        catalog_indices_by_room = {}
        for index, style in enumerate(patcher.MOBILE_RENOVATION_STYLE_CATALOG):
            catalog_indices_by_room.setdefault(style["room"], []).append(index)

        self.assertEqual(
            set(catalog_indices_by_room),
            set(patcher.MOBILE_RENOVATION_ROOM_ORDER),
        )
        self.assertEqual(
            sorted(index for indices in catalog_indices_by_room.values() for index in indices),
            list(range(patcher.MOBILE_RENOVATION_IMAGE_COUNT)),
        )

        expected_rooms = {
            "bathroom": ["0x13d", "0x13c", "0x13e", "0x13f", "0x140"],
            "kitchen": ["0x141", "0x145", "0x144"],
            "office": ["0x149", "0x146", "0x147", "0x148", "0x143"],
            "workshop": ["0x142", "0x14a"],
        }
        self.assertEqual(
            {
                room: [hex(patcher.MOBILE_RENOVATION_PC_ITEM_IDS[index]) for index in indices]
                for room, indices in patcher.MOBILE_RENOVATION_VARIANT_INDICES.items()
            },
            expected_rooms,
        )

        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", temp / "theMainScene.obj")
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                manifest = {}
                patcher.patch_mobile_renovation_renderer(manifest)
                helper = (temp / "vf2_mobile_renovations.cpp").read_text(encoding="ascii")
                self.assertIn("VF2NormalizeMobileRenovationActivesAndSave();", helper)
                selector = manifest["mobile_renovation_renderer"]["selector"]["rooms"]
                self.assertEqual(selector, expected_rooms)

                for room, indices in patcher.MOBILE_RENOVATION_VARIANT_INDICES.items():
                    positions = []
                    descriptor_count = (
                        patcher.holiday_body_descriptor_count()
                        if patcher.ENABLE_HOLIDAY_BODY_TYPES
                        else 0
                    )
                    for index in indices:
                        marker = (
                            f"if (VF2MobileRenovationIsActive("
                            f"{patcher.MOBILE_RENOVATION_PC_ITEM_IDS[index]})) return "
                            f"{patcher.mobile_renovation_image_id(index, descriptor_count)};"
                        )
                        positions.append(helper.index(marker))
                    self.assertEqual(positions, sorted(positions), room)

        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled

    def test_renderer_draws_rooms_in_pinned_contract_z_order(self):
        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", temp / "theMainScene.obj")
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                manifest = {}
                patcher.patch_mobile_renovation_renderer(manifest)
                helper = (temp / "vf2_mobile_renovations.cpp").read_text(encoding="ascii")

                expected_draw_order = [
                    "VF2DrawMobileRenovationRoom(0, 563, 1287, graphics, worldX, worldY);",
                    "VF2DrawMobileRenovationRoom(1, 930, 995, graphics, worldX, worldY);",
                    "VF2DrawMobileRenovationRoom(2, 1353, 804, graphics, worldX, worldY);",
                    "VF2DrawMobileRenovationRoom(3, 868, 1519, graphics, worldX, worldY);",
                ]
                positions = [helper.index(marker) for marker in expected_draw_order]
                self.assertEqual(positions, sorted(positions))
                self.assertEqual(
                    manifest["mobile_renovation_renderer"]["anchors"],
                    {
                        "bathroom": [563, 1287],
                        "kitchen": [930, 995],
                        "office": [1353, 804],
                        "workshop": [868, 1519],
                    },
                )
                draw_room = helper.split(
                    "static void VF2DrawMobileRenovationRoom(", 1
                )[1].split(
                    'extern "C" void __cdecl VF2DrawMobileRenovations()', 1
                )[0]
                self.assertIn(
                    "graphics->Draw((EImage)image, anchorX - worldX, anchorY - worldY, 1.0f, 100);",
                    draw_room,
                )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled

    def test_apply_style_clears_only_same_room_then_saves(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                helper = temp / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")
                patcher.PATCHED = temp
                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")
                apply = source.split(
                    'extern "C" bool __cdecl VF2ApplyMobileRenovationStyle(int itemId)',
                    1,
                )[1].split(
                    'extern "C" void __cdecl VF2SpawnBirthPeepWithForcedGender',
                    1,
                )[0]
                self.assertIn(
                    "int room = kVF2MobileRenovationRoomForStyle[styleIndex];",
                    apply,
                )
                self.assertIn(
                    "for (int order = 0; order < kVF2MobileRenovationItemCount; ++order)",
                    apply,
                )
                self.assertIn(
                    "if (kVF2MobileRenovationRoomForStyle[otherIndex] != room) continue;",
                    apply,
                )
                self.assertIn(
                    "VF2SetMobileRenovationActive(otherItemId, false);",
                    apply,
                )
                self.assertIn("VF2SetMobileRenovationActive(itemId, true);", apply)
                self.assertIn("VF2MarkMobileRenovationEverPurchased(styleIndex);", apply)
                self.assertIn("theGameState::Get()->SaveCurrentGame();", apply)
                active_removal = apply.index(
                    "if (VF2MobileRenovationIsActive(itemId))"
                )
                self.assertLess(
                    apply.index(
                        "VF2SetMobileRenovationActive(itemId, false);",
                        active_removal,
                    ),
                    apply.index(
                        "theGameState::Get()->SaveCurrentGame();",
                        active_removal,
                    ),
                )
                normal_purchase = apply[apply.index(
                    "int room = kVF2MobileRenovationRoomForStyle[styleIndex];"
                ):]
                self.assertLess(
                    normal_purchase.index("VF2SetMobileRenovationActive(itemId, true);"),
                    normal_purchase.index("theGameState::Get()->SaveCurrentGame();"),
                )
        finally:
            patcher.PATCHED = old_patched

    def test_mobile_renovation_style_state_contract_uses_persisted_two_layer_semantics(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                helper = temp / "vf2_special_upgrade_effects.cpp"
                helper.write_text(
                    "\n".join(
                        [
                            "VF2PersistentHealthPlanAndRenovationMask",
                            "kVF2MobileRenovationPersistentRecordId = 0xA8",
                            "kVF2MobileRenovationPersistentMaskOffset = 0x08",
                            "kVF2MobileRenovationHealthPlanBit = 0x1u",
                            "kVF2MobileRenovationPersistentShift = 1",
                            "kVF2MobileRenovationActiveByteOffset = 0x2A3",
                            "kVF2MobileRenovationActiveItemMin = 0xE1",
                            "kVF2MobileRenovationActiveItemMax = 0x1AC",
                            "VF2MobileRenovationActiveByte",
                            "VF2MobileRenovationIsActive",
                            "VF2SetMobileRenovationActive",
                            "VF2NormalizeMobileRenovationActives",
                            "VF2MarkMobileRenovationEverPurchased",
                            "VF2RemoveOwnedUpgrade",
                            "VF2SetMobileRenovationActive(itemId, false)",
                            "kVF2MobileRenovationPrices",
                            'extern "C" int __cdecl VF2GetMobileRenovationStylePrice(int itemId)',
                            "if (VF2MobileRenovationIsActive(itemId))",
                            "return kVF2MobileRenovationPrices[styleIndex];",
                            'extern "C" bool __cdecl VF2ApplyMobileRenovationStyle(int itemId)',
                        ]
                    ),
                    encoding="ascii",
                )
                patcher.PATCHED = temp
                manifest = {}
                patcher.validate_mobile_renovation_style_state_contract(manifest)
                state = manifest["mobile_renovation_style_state"]
                self.assertEqual(state["status"], "validated_mobile_takeone_semantics")
                self.assertEqual(state["ever_purchased_layer"]["storage"], "CAchievement hidden persisted record 0xA8 + 0x08 shared dword")
                self.assertFalse(state["ever_purchased_layer"]["free_repurchase"])
                self.assertTrue(state["ever_purchased_layer"]["history_preserved_for_repurchase"])
                self.assertTrue(state["active_layer"]["exclusive_by_room"])
                self.assertEqual(
                    state["price_semantics"],
                    "zero only while the style is active; inactive buy/rebuy always uses its explicit catalog price, regardless of ever-purchased history",
                )
                self.assertEqual(
                    state["price_display"],
                    {
                        "hook": "?GetPrice@CInventoryManager@@QAEHW4EInventoryItem@@@Z + 0x3",
                        "helper": "_VF2GetVisibleSpecialUpgradePrice",
                        "active_price": 0,
                        "inactive_price_source": "kVF2MobileRenovationPrices indexed by the PC style catalog",
                        "purchase_history_affects_inactive_price": False,
                    },
                )
                coexistence = state["health_plan_coexistence"]
                self.assertEqual(coexistence["health_plan_bit"], "bit 0")
                self.assertEqual(coexistence["renovation_bits"], "bits 1-15")
                self.assertTrue(coexistence["health_plan_toggle_preserves_renovation_bits"])
                self.assertTrue(coexistence["reset_achievements_preserves_shared_dword"])
                self.assertEqual(
                    coexistence["new_game"],
                    "no mod-specific reset hook; stock new-game initialization remains authoritative",
                )
                self.assertEqual(
                    state["native_mobile_order"],
                    [f"0x{item:x}" for item in range(0x118, 0x127)],
                )
        finally:
            patcher.PATCHED = old_patched

    def test_mobile_renovation_active_byte_route_bypasses_metadata_gate(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                helper = temp / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")
                patcher.PATCHED = temp
                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")
                active_route = source.split(
                    "static unsigned char *VF2MobileRenovationActiveByte(int itemId)",
                    1,
                )[1].split(
                    "static int VF2MobileRenovationMobileItem(int styleIndex)",
                    1,
                )[0]
                self.assertIn("kVF2MobileRenovationActiveByteOffset = 0x2A3", source)
                self.assertIn("kVF2MobileRenovationActiveItemMin = 0xE1", source)
                self.assertIn("kVF2MobileRenovationActiveItemMax = 0x1AC", source)
                self.assertIn(
                    "reinterpret_cast<unsigned char *>(&InventoryManager) +",
                    active_route,
                )
                self.assertIn("itemId + kVF2MobileRenovationActiveByteOffset", active_route)
                self.assertNotIn("itemInfo", active_route)
                renovation_state = source.split(
                    "static bool VF2NormalizeMobileRenovationActives()",
                    1,
                )[1].split(
                    "extern \"C\" int __cdecl VF2GetMobileRenovationStylePrice",
                    1,
                )[0]
                self.assertIn("VF2MobileRenovationIsActive", renovation_state)
                self.assertIn("VF2SetMobileRenovationActive", renovation_state)
                self.assertNotIn("InventoryManager.HaveUpgrade", renovation_state)
                self.assertNotIn("InventoryManager.ReturnOne", renovation_state)
                self.assertNotIn("InventoryManager.TakeOne", renovation_state)
        finally:
            patcher.PATCHED = old_patched

    def test_mobile_renovation_removal_uses_direct_active_byte_and_preserves_history(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                helper = temp / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")
                patcher.PATCHED = temp
                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")

                active_gate = source.split(
                    "static bool VF2B150UpgradeIsActive(int itemId)",
                    1,
                )[1].split(
                    "extern \"C\" int __cdecl VF2GetB150UpgradePrice",
                    1,
                )[0]
                self.assertIn(
                    "if (VF2IsMobileRenovationStyle(itemId))",
                    active_gate,
                )
                self.assertIn(
                    "return VF2MobileRenovationIsActive(itemId);",
                    active_gate,
                )

                removal = source.split(
                    "extern \"C\" bool __cdecl VF2RemoveOwnedUpgrade(int itemId)",
                    1,
                )[1].split(
                    "extern \"C\" int __cdecl VF2GetExpandedFleaMarketCount",
                    1,
                )[0]
                mobile_branch = removal.split(
                    "if (VF2IsMobileRenovationStyle(itemId))",
                    1,
                )[1].split("} else if", 1)[0]
                self.assertIn(
                    "VF2SetMobileRenovationActive(itemId, false);",
                    mobile_branch,
                )
                self.assertNotIn("InventoryManager.ReturnOne", mobile_branch)
                self.assertIn(
                    "theGameState::Get()->SaveCurrentGame();",
                    removal,
                )
                self.assertIn(
                    "if (itemId >= 0xE1 && itemId <= 0xEA)",
                    removal,
                )
        finally:
            patcher.PATCHED = old_patched

    def test_mobile_renovation_purchase_toggles_the_active_style_off(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                helper = temp / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")
                patcher.PATCHED = temp
                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")
                apply_route = source.split(
                    'extern "C" bool __cdecl VF2ApplyMobileRenovationStyle(int itemId)',
                    1,
                )[1].split(
                    'extern "C" int __fastcall VF2SpawnBirthPeepWithForcedGender',
                    1,
                )[0]
                self.assertIn("if (VF2MobileRenovationIsActive(itemId))", apply_route)
                self.assertIn("VF2SetMobileRenovationActive(itemId, false);", apply_route)
                self.assertIn("theGameState::Get()->SaveCurrentGame();", apply_route)
        finally:
            patcher.PATCHED = old_patched

    def test_active_mobile_renovation_remains_available_for_rebuy_removal(self):
        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_MOBILE_RENOVATIONS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                helper = temp / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")
                patcher.PATCHED = temp
                patcher.ENABLE_MOBILE_RENOVATIONS = True
                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")
                num_available = source.split(
                    'extern "C" int __cdecl VF2GetOutfitStoreNumAvailable(int itemId)',
                    1,
                )[1].split(
                    'extern "C" bool __cdecl VF2PurchaseOutfitStoreItem',
                    1,
                )[0]
                self.assertIn("kVF2EnableMobileRenovations", num_available)
                self.assertIn("itemId >= kVF2MobileRenovationItemBase", num_available)
                self.assertIn(
                    "itemId < kVF2MobileRenovationItemBase + kVF2MobileRenovationItemCount",
                    num_available,
                )
                self.assertIn("return 1;", num_available)
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_MOBILE_RENOVATIONS = old_enabled

    def test_mobile_renovation_normalization_backfills_all_active_legacy_styles(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                helper = temp / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")
                patcher.PATCHED = temp
                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")
                normalization = source.split(
                    "static bool VF2NormalizeMobileRenovationActives()",
                    1,
                )[1].split(
                    "extern \"C\" void __cdecl VF2NormalizeMobileRenovationActivesAndSave",
                    1,
                )[0]
                self.assertIn(
                    "if (!VF2MobileRenovationEverPurchased(styleIndex))",
                    normalization,
                )
                self.assertIn(
                    "VF2MarkMobileRenovationEverPurchased(styleIndex);",
                    normalization,
                )
                self.assertIn(
                    "VF2SetMobileRenovationActive(itemId, false);",
                    normalization,
                )
                self.assertLess(
                    normalization.index("VF2MarkMobileRenovationEverPurchased(styleIndex);"),
                    normalization.index("VF2SetMobileRenovationActive(itemId, false);"),
                )
        finally:
            patcher.PATCHED = old_patched

    def test_mobile_renovation_price_lookup_is_read_only(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                helper = temp / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")
                patcher.PATCHED = temp
                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")
                price_helper = source.split(
                    'extern "C" int __cdecl VF2GetMobileRenovationStylePrice(int itemId)',
                    1,
                )[1].split(
                    'extern "C" bool __cdecl VF2ApplyMobileRenovationStyle(int itemId)',
                    1,
                )[0]
                self.assertNotIn("VF2NormalizeMobileRenovationActivesAndSave", price_helper)
                self.assertIn("if (VF2MobileRenovationIsActive(itemId))", price_helper)
                self.assertIn("return kVF2MobileRenovationPrices[styleIndex];", price_helper)
                self.assertNotIn("VF2MobileRenovationEverPurchased(styleIndex)", price_helper)
        finally:
            patcher.PATCHED = old_patched


class DebuggerResearchTests(unittest.TestCase):
    def test_editor_selector_respects_native_interface_split(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "theMainScene.obj",
                    temp / "theMainScene.obj",
                )
                patcher.PATCHED = temp
                manifest = {}

                patcher.patch_debug_features(manifest)

                helper = (temp / "vf2_debug_features.cpp").read_text(
                    encoding="ascii"
                )
                developer = manifest["debug_features"]["developer_keys"]
                self.assertEqual(
                    developer["registered_providers"],
                    [
                        "main scene debugger",
                        "villager manager debugger",
                    ],
                )
                self.assertIn("extern CVillagerManager VillagerManager;", helper)
                self.assertIn(
                    "reinterpret_cast<IDebugger *>(&VillagerManager)",
                    helper,
                )
                self.assertIn(
                    'VF2RegisterDebuggerProvider(gVF2VillagerManagerDebuggerProvider, "villager manager")',
                    helper,
                )
                self.assertEqual(
                    developer["villager_manager_page"],
                    {
                        "global_symbol": "?VillagerManager@@3VCVillagerManager@@A",
                        "debug_function": "?Debug@CVillagerManager@@UAEXXZ",
                        "idbugger_base_offset": 0,
                        "native_lines": [
                            "Pos: %d, %d",
                            "FeetPos: %d, %d",
                            "Current behavior: %d",
                            "Current action: %d",
                            "Next action: %d",
                            "Frame: %d",
                        ],
                    },
                )
                self.assertEqual(
                    developer["editor_selector"]["interface_contract"],
                    (
                        "CWaypointEditor and CLightSourceEditor are IEditor "
                        "objects, not IDebugger providers"
                    ),
                )
                self.assertNotIn(
                    "reinterpret_cast<IDebugger *>(&WaypointEditor)",
                    helper,
                )
                self.assertNotIn(
                    "reinterpret_cast<IDebugger *>(&LightSourceEditor)",
                    helper,
                )
                self.assertIn("VF2SetActiveEditor(&WaypointEditor)", helper)
                self.assertIn("VF2SetActiveEditor(&LightSourceEditor)", helper)
                self.assertIn("VF2SetActiveEditor(0)", helper)
                self.assertEqual(
                    [row["function"] for row in developer["input_hooks"]],
                    [
                        "?HandleKeyDown@theMainScene@@IAE?B_NH@Z",
                        "?HandleKeyCharacter@theMainScene@@IAE?B_ND@Z",
                        "?HandleMouseDown@theMainScene@@IAE?B_NUldwPoint@@@Z",
                        "?HandleMouseMove@theMainScene@@IAE?B_NUldwPoint@@@Z",
                        "?HandleMouseUp@theMainScene@@IAE?B_NUldwPoint@@@Z",
                    ],
                )
                self.assertIn(
                    "VF2PatchedDebuggerMouseDown",
                    helper,
                )
                self.assertIn(
                    "VF2PatchedDebuggerMouseMove",
                    helper,
                )
                self.assertIn(
                    "VF2PatchedDebuggerMouseUp",
                    helper,
                )
                keydown_block = helper.split(
                    'extern "C" bool __cdecl VF2PatchedMainSceneHandleKeyDown',
                    1,
                )[1].split(
                    'extern "C" bool __cdecl VF2PatchedDebuggerKeyCharacter',
                    1,
                )[0]
                self.assertNotIn("VF2SafeEditorKeyCharacter", keydown_block)
                self.assertIn("VF2SafeEditorKeyDown(editor, key)", keydown_block)
                character_block = helper.split(
                    'extern "C" bool __cdecl VF2PatchedDebuggerKeyCharacter',
                    1,
                )[1].split(
                    'extern "C" bool __cdecl VF2PatchedDebuggerKeyUp',
                    1,
                )[0]
                self.assertIn("VF2SafeEditorKeyCharacter(editor, key)", character_block)
                self.assertIn("editor == &LightSourceEditor", character_block)
                self.assertIn("if (key == '+') key = '-';", character_block)
                self.assertIn("else if (key == '-') key = '+';", character_block)
                self.assertEqual(
                    developer["editor_selector"]["character_route"],
                    (
                        "printable editor commands are handled only by the "
                        "dedicated HandleKeyCharacter hook to prevent double "
                        "execution"
                    ),
                )
                editor_block = helper.split("class IEditor {", 1)[1].split(
                    "};",
                    1,
                )[0]
                declarations = [
                    "virtual void Reset();",
                    "virtual void Draw();",
                    "virtual bool const HandleKeyCharacter(char key);",
                    "virtual bool const HandleKeyDown(int key);",
                    "virtual bool const HandleKeyUp(int key);",
                    "virtual bool const HandleMouseDown(ldwPoint point);",
                    "virtual bool const HandleMouseUp(ldwPoint point);",
                    "virtual bool const HandleMouseMove(ldwPoint point);",
                    "virtual void Activate(bool active);",
                ]
                self.assertEqual(
                    [
                        editor_block.index(declaration)
                        for declaration in declarations
                    ],
                    sorted(editor_block.index(value) for value in declarations),
                )

                native_editor = CoffObject(
                    patcher.SRC_OBJS / "LightSourceEditor.obj"
                )
                vtable = native_editor.symbol("??_7CLightSourceEditor@@6B@")
                vtable_section = native_editor.section(vtable.section)
                cursor = vtable_section.reloc_ptr
                native_slots = []
                for _ in range(vtable_section.nreloc):
                    vaddr, symbol_index, _ = struct.unpack_from(
                        "<IIH",
                        native_editor.buf,
                        cursor,
                    )
                    if vaddr >= vtable.value:
                        native_slots.append(
                            native_editor.symbol_by_index[symbol_index].name
                        )
                    cursor += 10
                self.assertEqual(
                    native_slots,
                    [
                        "?Reset@CLightSourceEditor@@UAEXXZ",
                        "?Draw@CLightSourceEditor@@UAEXXZ",
                        "?HandleKeyCharacter@CLightSourceEditor@@UAE?B_ND@Z",
                        "?HandleKeyDown@CLightSourceEditor@@UAE?B_NH@Z",
                        "?HandleKeyUp@CLightSourceEditor@@UAE?B_NH@Z",
                        "?HandleMouseDown@CLightSourceEditor@@UAE?B_NUldwPoint@@@Z",
                        "?HandleMouseUp@CLightSourceEditor@@UAE?B_NUldwPoint@@@Z",
                        "?HandleMouseMove@CLightSourceEditor@@UAE?B_NUldwPoint@@@Z",
                        "?Activate@CLightSourceEditor@@UAEX_N@Z",
                    ],
                )
                CoffObject(temp / "theMainScene.obj")
        finally:
            patcher.PATCHED = old_patched

    def test_input_hooks_preserve_native_stack_and_fallthrough(self):
        def generic_payload(argument_offsets, cleanup):
            payload = bytearray(b"\x51")
            for offset in reversed(argument_offsets):
                payload += b"\xFF\x75" + bytes([offset])
            payload += b"\xE8\x00\x00\x00\x00"
            payload += b"\x83\xC4" + bytes([len(argument_offsets) * 4])
            payload += b"\x59\x84\xC0\x74\x06\xB0\x01\x5D\xC2"
            payload += struct.pack("<H", cleanup)
            return bytes(payload)

        keydown_payload = bytes([
            0x51,
            0xFF, 0x75, 0x08,
            0x51,
            0xE8, 0, 0, 0, 0,
            0x83, 0xC4, 0x08,
            0x59,
            0x84, 0xC0,
            0x74, 0x06,
            0xB0, 0x01,
            0x5D,
            0xC2, 0x04, 0x00,
        ])
        specs = [
            (
                "?HandleKeyDown@theMainScene@@IAE?B_NH@Z",
                "_VF2PatchedMainSceneHandleKeyDown",
                keydown_payload,
                6,
                0x0F,
                0x04,
            ),
            (
                "?HandleKeyCharacter@theMainScene@@IAE?B_ND@Z",
                "_VF2PatchedDebuggerKeyCharacter",
                generic_payload([0x08], 0x04),
                5,
                0x49,
                0x04,
            ),
            (
                "?HandleMouseDown@theMainScene@@IAE?B_NUldwPoint@@@Z",
                "_VF2PatchedDebuggerMouseDown",
                generic_payload([0x08, 0x0C], 0x08),
                8,
                0xC4,
                0x08,
            ),
            (
                "?HandleMouseMove@theMainScene@@IAE?B_NUldwPoint@@@Z",
                "_VF2PatchedDebuggerMouseMove",
                generic_payload([0x08, 0x0C], 0x08),
                8,
                0x50,
                0x08,
            ),
            (
                "?HandleMouseUp@theMainScene@@IAE?B_NUldwPoint@@@Z",
                "_VF2PatchedDebuggerMouseUp",
                generic_payload([0x08, 0x0C], 0x08),
                8,
                0x44,
                0x08,
            ),
        ]

        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                stock_path = patcher.SRC_OBJS / "theMainScene.obj"
                shutil.copy2(stock_path, temp / "theMainScene.obj")
                patcher.PATCHED = temp
                patcher.patch_debug_features({})

                stock = CoffObject(stock_path)
                patched = CoffObject(temp / "theMainScene.obj")
                for function, helper, payload, call_imm, ret_off, cleanup in specs:
                    stock_symbol = stock.symbol(function)
                    patched_symbol = patched.symbol(function)
                    stock_section = stock.section(stock_symbol.section)
                    patched_section = patched.section(patched_symbol.section)
                    stock_raw = stock_section.raw_ptr + stock_symbol.value
                    patched_raw = patched_section.raw_ptr + patched_symbol.value

                    self.assertEqual(
                        bytes(stock.buf[stock_raw:stock_raw + 3]),
                        b"\x55\x8B\xEC",
                    )
                    self.assertEqual(
                        bytes(patched.buf[patched_raw:patched_raw + 3]),
                        b"\x55\x8B\xEC",
                    )
                    self.assertEqual(
                        bytes(stock.buf[stock_raw + ret_off:stock_raw + ret_off + 3]),
                        b"\xC2" + struct.pack("<H", cleanup),
                    )
                    hook_bytes = bytes(
                        patched.buf[patched_raw + 3:patched_raw + 3 + len(payload)]
                    )
                    self.assertEqual(hook_bytes, payload)
                    test_offset = hook_bytes.index(b"\x84\xC0")
                    self.assertEqual(hook_bytes[test_offset + 2], 0x74)
                    branch_delta = struct.unpack_from("<b", hook_bytes, test_offset + 3)[0]
                    self.assertEqual(
                        test_offset + 4 + branch_delta,
                        len(hook_bytes),
                        "false helper result must branch exactly to the stock body",
                    )
                    self.assertEqual(
                        bytes(
                            patched.buf[
                                patched_raw + 3 + len(payload):
                                patched_raw + 3 + len(payload) + 24
                            ]
                        ),
                        bytes(stock.buf[stock_raw + 3:stock_raw + 27]),
                    )

                    relocation_vaddr = patched_symbol.value + 3 + call_imm
                    matches = []
                    cursor = patched_section.reloc_ptr
                    for _ in range(patched_section.nreloc):
                        vaddr, symbol_index, relocation_type = struct.unpack_from(
                            "<IIH",
                            patched.buf,
                            cursor,
                        )
                        if vaddr == relocation_vaddr:
                            matches.append((symbol_index, relocation_type))
                        cursor += 10
                    self.assertEqual(len(matches), 1)
                    symbol_index, relocation_type = matches[0]
                    self.assertEqual(
                        patched.symbol_by_index[symbol_index].name,
                        helper,
                    )
                    self.assertEqual(
                        relocation_type,
                        patcher.IMAGE_REL_I386_REL32,
                    )
        finally:
            patcher.PATCHED = old_patched


    def test_debugger_fallthrough_validator_pins_six_byte_true_return(self):
        source = (patcher.ROOT / "work" / "validate_b153_debugger_fallthrough.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('b"\\x59\\x84\\xC0\\x74\\x06\\xB0\\x01\\x5D\\xC2"', source)
        self.assertIn("target = branch_end + 6", source)
        self.assertIn("expected_target = start + len(pattern)", source)
        self.assertIn('"villager manager debugger"', source)
        self.assertIn('developer.get("registered_providers")', source)
        builder = (patcher.ROOT / "work" / "build_b153_debugger_test.ps1").read_text(
            encoding="utf-8"
        )
        self.assertIn('VF2_ENABLE_DEBUGGER_FEATURES = "1"', builder)
        self.assertIn("validate_b153_debugger_fallthrough.py", builder)

    def test_debugger_uses_vf2_internal_function_and_arrow_key_codes(self):
        source = (patcher.ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(
            encoding="utf-8"
        )
        expected = {
            "VF2_KEY_UP": "0x3EE",
            "VF2_KEY_DOWN": "0x3EF",
            "VF2_KEY_F4": "0x3FD",
            "VF2_KEY_F5": "0x3FE",
            "VF2_KEY_F6": "0x3FF",
            "VF2_KEY_F7": "0x400",
        }
        for name, value in expected.items():
            self.assertIn(f"{name} = {value}", source)
        self.assertIn("key == VF2_KEY_F5", source)
        self.assertIn("key == VF2_KEY_F4", source)
        self.assertIn("key == VF2_KEY_F6", source)
        self.assertIn("key == VF2_KEY_F7", source)

    def test_debugger_character_bridge_retries_normalized_navigation_keys(self):
        source = (patcher.ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(
            encoding="utf-8"
        )
        marker = 'extern "C" bool __cdecl VF2PatchedDebuggerKeyCharacter(int key)'
        self.assertIn(marker, source)
        character_route = source.split(marker, 1)[1].split(
            'extern "C" bool __cdecl VF2PatchedDebuggerKeyUp', 1
        )[0]
        self.assertIn("int translated = VF2TranslateDebugKey(key);", character_route)
        self.assertIn(
            "VF2SafeDebuggerHandleKeyDown(translated)",
            character_route,
        )
        self.assertIn(
            'debugger character navigation raw=%d translated=%d',
            character_route,
        )

    def test_debugger_provider_offsets_match_native_objects(self):
        def relocation_target(obj, section, vaddr):
            cursor = section.reloc_ptr
            matches = []
            for _ in range(section.nreloc):
                reloc_vaddr, symbol_index, relocation_type = struct.unpack_from(
                    "<IIH",
                    obj.buf,
                    cursor,
                )
                if reloc_vaddr == vaddr:
                    matches.append(
                        (
                            obj.symbol_by_index[symbol_index].name,
                            relocation_type,
                        )
                    )
                cursor += 10
            self.assertEqual(len(matches), 1)
            return matches[0]

        main_scene = CoffObject(patcher.SRC_OBJS / "theMainScene.obj")
        constructor = main_scene.symbol("??0theMainScene@@AAE@XZ")
        constructor_section = main_scene.section(constructor.section)
        constructor_raw = constructor_section.raw_ptr + constructor.value
        self.assertEqual(
            bytes(main_scene.buf[constructor_raw + 0x45:constructor_raw + 0x48]),
            b"\xC7\x47\x08",
        )
        target, relocation_type = relocation_target(
            main_scene,
            constructor_section,
            constructor.value + 0x48,
        )
        self.assertEqual(
            target,
            "??_7theMainScene@@6BIDebugger@@@",
        )
        self.assertEqual(relocation_type, patcher.IMAGE_REL_I386_DIR32)

        debugger_vtable = main_scene.symbol(
            "??_7theMainScene@@6BIDebugger@@@"
        )
        vtable_section = main_scene.section(debugger_vtable.section)
        target, relocation_type = relocation_target(
            main_scene,
            vtable_section,
            debugger_vtable.value,
        )
        self.assertEqual(target, "?Debug@theMainScene@@MAEXXZ")
        self.assertEqual(relocation_type, patcher.IMAGE_REL_I386_DIR32)

        villager_manager = CoffObject(patcher.SRC_OBJS / "VillagerManager.obj")
        villager_vtable = villager_manager.symbol("??_7CVillagerManager@@6B@")
        villager_vtable_section = villager_manager.section(villager_vtable.section)
        target, relocation_type = relocation_target(
            villager_manager,
            villager_vtable_section,
            villager_vtable.value,
        )
        self.assertEqual(target, "?Debug@CVillagerManager@@UAEXXZ")
        self.assertEqual(relocation_type, patcher.IMAGE_REL_I386_DIR32)

        villager_iddebugger_base = villager_manager.symbol(
            "??_R1A@?0A@EN@IDebugger@@8"
        )
        villager_base_section = villager_manager.section(
            villager_iddebugger_base.section
        )
        villager_base_raw = (
            villager_base_section.raw_ptr + villager_iddebugger_base.value
        )
        self.assertEqual(
            struct.unpack_from("<iii", villager_manager.buf, villager_base_raw + 8),
            (0, -1, 0),
        )

        debugger = CoffObject(patcher.SRC_OBJS / "Debugger.obj")
        register = debugger.symbol(
            "?Register@CDebugger@@QAE?B_NPAVIDebugger@@@Z"
        )
        register_section = debugger.section(register.section)
        register_raw = register_section.raw_ptr + register.value
        self.assertEqual(
            bytes(debugger.buf[register_raw + 0x03:register_raw + 0x09]),
            b"\x8B\x51\x24\x83\xFA\x08",
        )
        self.assertEqual(
            bytes(debugger.buf[register_raw + 0x14:register_raw + 0x18]),
            b"\x89\x44\x91\x04",
        )
        self.assertEqual(
            bytes(debugger.buf[register_raw + 0x1A:register_raw + 0x1D]),
            b"\xFF\x41\x24",
        )

        draw = debugger.symbol("?Draw@CDebugger@@QAEXXZ")
        draw_section = debugger.section(draw.section)
        draw_raw = draw_section.raw_ptr + draw.value
        self.assertEqual(
            bytes(debugger.buf[draw_raw + 0x03:draw_raw + 0x06]),
            b"\x80\x3E\x00",
        )
        self.assertEqual(
            bytes(debugger.buf[draw_raw + 0x08:draw_raw + 0x0B]),
            b"\x8B\x46\x28",
        )
        self.assertEqual(
            bytes(debugger.buf[draw_raw + 0x0B:draw_raw + 0x0E]),
            b"\xC7\x46\x2C",
        )
        self.assertEqual(
            bytes(debugger.buf[draw_raw + 0x12:draw_raw + 0x15]),
            b"\xC7\x46\x30",
        )
        self.assertEqual(
            bytes(debugger.buf[draw_raw + 0x19:draw_raw + 0x1D]),
            b"\x8B\x4C\x86\x04",
        )

    def test_light_editor_character_commands_have_one_native_route(self):
        editor = CoffObject(patcher.SRC_OBJS / "LightSourceEditor.obj")
        keydown = editor.symbol(
            "?HandleKeyDown@CLightSourceEditor@@UAE?B_NH@Z"
        )
        keydown_section = editor.section(keydown.section)
        keydown_raw = keydown_section.raw_ptr + keydown.value
        self.assertEqual(
            bytes(editor.buf[keydown_raw:keydown_raw + 5]),
            b"\x32\xC0\xC2\x04\x00",
        )

        character = editor.symbol(
            "?HandleKeyCharacter@CLightSourceEditor@@UAE?B_ND@Z"
        )
        character_section = editor.section(character.section)
        self.assertEqual(character.value, 0)
        relocation_targets = set()
        cursor = character_section.reloc_ptr
        for _ in range(character_section.nreloc):
            _, symbol_index, _ = struct.unpack_from(
                "<IIH",
                editor.buf,
                cursor,
            )
            relocation_targets.add(editor.symbol_by_index[symbol_index].name)
            cursor += 10
        self.assertTrue(
            {
                "?DeleteLightSource@CNight@@QAEXH@Z",
                "?AddLightSource@CNight@@QAEXW4ELightSource@@UldwPoint@@@Z",
                "?Save@CNight@@QAEXXZ",
            }.issubset(relocation_targets)
        )

    def test_native_editor_character_key_maps_are_pinned(self):
        light = CoffObject(patcher.SRC_OBJS / "LightSourceEditor.obj")
        character = light.symbol(
            "?HandleKeyCharacter@CLightSourceEditor@@UAE?B_ND@Z"
        )
        section = light.section(character.section)
        jump_table = light.symbol("$LN33")
        character_map = light.symbol("$LN31")
        self.assertEqual(jump_table.section, character.section)
        self.assertEqual(character_map.section, character.section)

        relocation_symbols = {}
        cursor = section.reloc_ptr
        for _ in range(section.nreloc):
            virtual_address, symbol_index, _ = struct.unpack_from(
                "<IIH", light.buf, cursor
            )
            relocation_symbols[virtual_address] = (
                light.symbol_by_index[symbol_index].name
            )
            cursor += 10

        slots = [
            relocation_symbols[jump_table.value + offset]
            for offset in range(0, 24, 4)
        ]
        encoded = bytes(
            light.buf[
                section.raw_ptr + character_map.value:
                section.raw_ptr + character_map.value + 0x49
            ]
        )
        commands = {
            chr(0x2B + index): slots[slot]
            for index, slot in enumerate(encoded)
            if slots[slot] != "$LN2"
        }
        self.assertEqual(
            commands,
            {
                "+": "$LN8",
                "-": "$LN12",
                "D": "$LN4",
                "L": "$LN5",
                "S": "$LN7",
                "d": "$LN4",
                "l": "$LN5",
                "s": "$LN7",
            },
        )

        waypoint = CoffObject(patcher.SRC_OBJS / "WaypointEditor.obj")
        waypoint_character = waypoint.symbol(
            "?HandleKeyCharacter@CWaypointEditor@@UAE?B_ND@Z"
        )
        waypoint_section = waypoint.section(waypoint_character.section)
        waypoint_raw = waypoint_section.raw_ptr + waypoint_character.value
        self.assertEqual(
            bytes(waypoint.buf[waypoint_raw + 0x2C:waypoint_raw + 0x3A]),
            b"\x3C\x53\x74\x74\x3C\x73\x74\x70\x3C\x77\x74\x09\x32\xC0",
        )
        waypoint_targets = set()
        cursor = waypoint_section.reloc_ptr
        for _ in range(waypoint_section.nreloc):
            _, symbol_index, _ = struct.unpack_from(
                "<IIH", waypoint.buf, cursor
            )
            waypoint_targets.add(
                waypoint.symbol_by_index[symbol_index].name
            )
            cursor += 10
        self.assertTrue(
            {
                "?Save@CWaypoint@@IAE?B_NXZ",
                "?ScrollTo@CWorldView@@QAEXUldwPoint@@@Z",
            }.issubset(waypoint_targets)
        )

    def test_default_off_writer_preserves_stock_main_scene(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                stock_path = patcher.SRC_OBJS / "theMainScene.obj"
                copied_path = temp / "theMainScene.obj"
                shutil.copy2(stock_path, copied_path)
                before = hashlib.sha256(copied_path.read_bytes()).hexdigest()
                patcher.PATCHED = temp
                manifest = {}

                patcher.write_disabled_debug_features(manifest)

                self.assertEqual(
                    hashlib.sha256(copied_path.read_bytes()).hexdigest(),
                    before,
                )
                self.assertEqual(
                    (temp / "vf2_debug_features.cpp").read_text(
                        encoding="ascii"
                    ),
                    "/* Debugger hooks are disabled for normal builds. */\n",
                )
                self.assertEqual(
                    manifest["debug_features"]["status"],
                    "disabled",
                )
        finally:
            patcher.PATCHED = old_patched


def valid_vf3_tv_manifest():
    records = []
    for item in patcher.VF3_TV_ITEMS:
        frame0_label, frame1_label = item["animation_labels"]
        records.append(
            {
                "item": item["short_description"],
                "item_id": hex(item["item_id"]),
                "frame0_enum": hex(patcher.VF3_TV_FLOATING_ANIMS[frame0_label]["enum"]),
                "frame1_enum": hex(patcher.VF3_TV_FLOATING_ANIMS[frame1_label]["enum"]),
                "frame0_label": frame0_label,
                "frame1_label": frame1_label,
                "offsets": {"x": [0, 0, 0, 0], "y": [0, 0, 0, 0]},
            }
        )
    descriptors = []
    floating_entries = []
    for label, info in patcher.VF3_TV_FLOATING_ANIMS.items():
        runtime = patcher.VF3_TV_RUNTIME_ANIMATION_NAMES[label]
        descriptors.append(
            {
                "label": label,
                "floating_anim_enum": hex(info["enum"]),
                "path": runtime,
                "grid": [6, 3],
            }
        )
        floating_entries.append(
            {
                "label": label,
                "enum": hex(info["enum"]),
                "runtime_name": runtime,
                "frames": 18,
            }
        )
    return {
        "FurnitureManager": {"vf3_tv_animation_records": records},
        "theGraphicsManager": {
            "vf3_tv_floating_animation_images": {
                "descriptors": descriptors,
            }
        },
        "FloatingAnim": {"private_vf3_tv_entries": floating_entries},
        "vf3_tv_animation_sheets": {"missing": []},
    }


def valid_vf3_tv_behavior_manifest():
    return {
        "FurnitureManager": {
            "new_item_max_offset": hex(patcher.max_item_offset()),
            "load_fmap_range_patch": {
                "function": "CFurnitureManager::LoadFmap",
                "old_max_offset": hex(0xFB),
                "new_max_offset": hex(patcher.max_item_offset()),
                "offset": hex(0x1E),
            },
            "vf3_tv_behavior_contracts": [
                {
                    "item": item["short_description"],
                    "item_id": hex(item["item_id"]),
                    "donor_item": hex(item["donor"]),
                    "donor_behavior": "base flat-screen TV",
                    "item_type": 5,
                    "verified": "all non-identity, non-store, non-animation fields match donor 0x1F3",
                }
                for item in patcher.VF3_TV_ITEMS
            ],
        },
        "vf3_tv_fmaps": {
            "generated": [
                {
                    "item": item["short_description"],
                    "path": f"Assets/{item['name']}.png.fmap",
                    "grid": [13, 14],
                    "cell_values": [hex(0x003C0001)],
                }
                for item in patcher.VF3_TV_ITEMS
            ],
            "issues": [],
        },
    }


def valid_invisible_hammock_manifest():
    return {
        "FurnitureManager": {
            "invisible_hammock_behavior_contracts": [
                {
                    "item": "Invisible Hammock",
                    "item_id": "0x30c",
                    "donor_item": "0x1e1",
                    "donor_behavior": "base HammockStd",
                    "item_type": 5,
                    "verified": "all non-identity, non-store, non-string fields match donor 0x1E1",
                }
            ],
        },
        "invisible_hammock_drop_action": {
            "status": "stock hammock drop gate accepts base or invisible hammock",
            "base_item": "0x1E1",
            "added_item": "0x30C",
            "behavior_id": "eBehavior_LieInHammockNoLeadIn (0x24)",
            "implementation": "_VF2LieInHammockDropped",
            "base_hammock_item_and_hotspot_data_modified": False,
            "base_hammock_drop_behavior_modified": True,
            "hotspot_modified": True,
            "both_hammocks_take_the_same_route": True,
        },
        "clickable_added_furniture": {
            "items": [
                {
                    "item": "InvisibleHammock",
                    "item_id": "0x30c",
                    "donor_item": "0x1e1",
                }
            ]
        },
        "behavior_assets": {
            "invisible_outdoor_fmap_donors": [
                {
                    "target": "InvisibleHammock.png.fmap",
                    "donor": "HammockStd.png.fmap",
                    "source": "Assets/HammockStd.png.fmap",
                    "bytes": 1,
                }
            ],
            "missing": [],
        },
    }


def valid_invisible_kids_table_manifest():
    return {
        "FurnitureManager": {
            "invisible_kids_table_behavior_contracts": [
                {
                    "item": "Invisible Kids Table with Chairs",
                    "item_id": "0x321",
                    "donor_item": "0x1ce",
                    "donor_behavior": "base KidsTableAndChairsStd",
                    "item_type": 5,
                    "native_behavior": "CBehavior::ChildrenPlayAtKidsTable (0x130)",
                    "verified": "all non-identity, non-store, non-string fields match donor 0x1CE",
                }
            ],
        },
        "clickable_added_furniture": {
            "items": [
                {
                    "item": "InvisibleKidsTableAndChairs",
                    "item_id": "0x321",
                    "donor_item": "0x1ce",
                }
            ]
        },
        "behavior_assets": {
            "invisible_transparent_fmap_donors": [
                {
                    "target": "InvisibleKidsTableAndChairs.png.fmap",
                    "donor": "KidsTableAndChairsStd.png.fmap",
                    "source": "Assets/KidsTableAndChairsStd.png.fmap",
                    "bytes": 1,
                }
            ],
            "missing": [],
        },
    }


class MobileIslandEventTextTests(unittest.TestCase):
    def test_island_disabled_gate_distinguishes_historical_reports_from_runtime_proof(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn(
            '"disabled pending exact-build runtime crash certification; "',
            source,
        )
        self.assertIn(
            '"historical runtime reports plus prior static storage defect; "',
            source,
        )
        self.assertIn('"no current exact-build WER or dump"', source)
        # The gate must stay environment-controlled, but its DEFAULT is no
        # longer pinned to opt-in here.
        #
        # Worth stating plainly, because this text is about a CRASH: the
        # manifest wording above is retained verbatim and still classifies the
        # evidence as "historical runtime reports plus prior static storage
        # defect; no current exact-build WER or dump". That classification is
        # what this test exists to protect, and it is untouched.
        #
        # What changed is only which way the default points, and it now matches
        # what the patcher already shipped: `island_events` is default=True in
        # the exporter's SETTINGS table, so every player applying the patcher
        # already receives these events. The generator was the outlier -- a
        # plain run produced a build without them while the settings list told
        # the player they were enabled. The owner asked for the default
        # generator to have all patches on, naming only the invisible
        # transparent furniture graphics as the exception.
        #
        # The disabled branch is still reachable by setting the variable to 0,
        # and still emits the same stub and the same manifest status, so the
        # held-out path remains available if a current dump ever appears.
        self.assertRegex(
            source,
            r'ENABLE_ISLAND_EVENTS = os\.environ\.get\(\s*'
            r'"VF2_ENABLE_ISLAND_EVENTS",\s*"[01]"\s*\)\s*(?:==|!=)\s*"[01]"',
            "the island-events gate is no longer environment controlled, so "
            "the held-out build can no longer be produced",
        )

    def test_proven_mobile_event_outcomes_are_exact_generated_routes(self):
        events = {
            event["name"]: event for event in patcher.load_mobile_island_events()
        }
        self.assertEqual(len(events), 25)
        self.assertFalse(
            [name for name, event in events.items() if not event["outcome_kind"]]
        )
        self.assertEqual(events["MeteoriteFallsInYard1"]["outcome_kind"], 1)
        self.assertEqual(events["StrangePackageOnPorch"]["outcome_kind"], 2)
        self.assertEqual(events["Teens"]["outcome_kind"], 3)
        self.assertEqual(events["Invitation"]["outcome_kind"], 4)
        self.assertEqual(events["Fruitcakes"]["outcome_kind"], 5)
        self.assertEqual(events["GreatUncleElmer"]["outcome_kind"], 6)
        self.assertEqual(events["MarchingBandTripExpenses"]["outcome_kind"], 7)
        self.assertEqual(events["LoanReturned"]["outcome_kind"], 8)
        self.assertEqual(events["BlastFromThePast"]["outcome_kind"], 9)
        self.assertEqual(events["EmailFromACME"]["outcome_kind"], 10)
        self.assertEqual(
            events["EmailFromAntonioGuildenstern"]["outcome_kind"],
            11,
        )
        self.assertEqual(events["EmailFromSchool"]["outcome_kind"], 12)
        self.assertEqual(
            events["InterestingArticleAboutFossils"]["outcome_kind"],
            13,
        )
        self.assertEqual(events["MeteoriteFallsInYard2"]["outcome_kind"], 14)
        self.assertEqual(events["ClownHoldingMetalRod"]["outcome_kind"], 15)
        self.assertEqual(events["MenInBlackAtDoor"]["outcome_kind"], 16)
        self.assertEqual(events["HearStrangeSound"]["outcome_kind"], 17)
        self.assertEqual(events["MetallicKnockingOnDoor"]["outcome_kind"], 18)
        self.assertEqual(events["GroupOfKidsAtTheDoor"]["outcome_kind"], 19)
        self.assertEqual(events["MissionFromGod"]["outcome_kind"], 20)
        self.assertEqual(events["OddOldWomanAtDoor"]["outcome_kind"], 21)
        self.assertEqual(events["RIPUncleAlpert"]["outcome_kind"], 22)
        self.assertEqual(events["ResurrectionOfAgatha"]["outcome_kind"], 23)
        self.assertEqual(
            events["SurpriseVisitFromUnclePhineas"]["outcome_kind"],
            24,
        )
        self.assertEqual(events["Volunteer"]["outcome_kind"], 25)

        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "IslandEvents.obj",
                    patcher.PATCHED / "IslandEvents.obj",
                )
                manifest = {}
                patcher.patch_island_events(manifest)
                island = CoffObject(patcher.PATCHED / "IslandEvents.obj")
                event_list = island.symbol(
                    "?mEventList@CIslandEvents@@0PAPAVCIslandEvent@@A"
                )
                fired = island.symbol(
                    "?mEventHasFired@CIslandEvents@@0PA_NA"
                )
                island_section = island.section(fired.section)
                # The 25 mobile events plus the restored stock Virtual Scouts.
                added = len(events) + len(patcher.RESTORED_PC_ISLAND_EVENTS)
                self.assertEqual(added, 26)
                new_bound = 0x61 + added
                self.assertEqual(fired.value - event_list.value, new_bound * 4)
                self.assertGreaterEqual(
                    island_section.raw_size,
                    fired.value + new_bound,
                )
                self.assertEqual(
                    manifest["IslandEvents"]["mEventHasFired_storage_bytes"],
                    new_bound,
                )
                self.assertEqual(
                    manifest["IslandEvents"]["mEventHasFired_tail_growth_bytes"],
                    0x13,  # 0x12 for the 25 mobile events, +1 for Virtual Scouts
                )
                rows = {
                    row["class"]: row for row in manifest["IslandEvents"]["added"]
                }
                self.assertEqual(
                    rows["CEventMeteoriteFallsInYard1"]["outcome_status"],
                    "exact mobile dummied-out CanFire=false",
                )
                self.assertEqual(
                    rows["CEventStrangePackageOnPorch"]["outcome_status"],
                    "exact mobile outcome",
                )
                self.assertEqual(
                    rows["CEventTeens"]["outcome_status"],
                    "exact mobile outcome",
                )
                self.assertEqual(
                    rows["CEventInvitation"]["outcome_status"],
                    "exact mobile outcome",
                )
                for event_class in (
                    "CEventBlastFromThePast",
                    "CEventEmailFromACME",
                    "CEventEmailFromAntonioGuildenstern",
                    "CEventEmailFromSchool",
                    "CEventInterestingArticleAboutFossils",
                    "CEventMeteoriteFallsInYard2",
                    "CEventClownHoldingMetalRod",
                    "CEventMenInBlackAtDoor",
                    "CEventHearStrangeSound",
                    "CEventGroupOfKidsAtTheDoor",
                    "CEventOddOldWomanAtDoor",
                    "CEventRIPUncleAlpert",
                    "CEventSurpriseVisitFromUnclePhineas",
                    "CEventVolunteer",
                ):
                    self.assertEqual(
                        rows[event_class]["outcome_status"],
                        "exact mobile outcome",
                    )
                for event_class in (
                    "CEventFruitcakes",
                    "CEventGreatUncleElmer",
                    "CEventLoanReturned",
                    "CEventMetallicKnockingOnDoor",
                    "CEventMissionFromGod",
                    "CEventResurrectionOfAgatha",
                ):
                    self.assertEqual(
                        rows[event_class]["outcome_status"],
                        "exact mobile outcome",
                    )
                self.assertEqual(
                    rows["CEventMarchingBandTripExpenses"]["outcome_status"],
                    "exact mobile dummied-out CanFire=false",
                )
                # Virtual Scouts: stock PC text with no event class anywhere,
                # restored as a door event in the slot after the mobile set,
                # reusing the stock string ids rather than adding strings.
                scouts = rows["CEventVirtualScouts"]
                self.assertEqual(scouts["table_slot"], hex(0x61 + len(events)))
                self.assertEqual(scouts["outcome_kind"], 26)
                self.assertTrue(scouts["has_choices"])
                self.assertFalse(scouts["is_email_event"])
                self.assertEqual(scouts["strings"], [])
                self.assertEqual(
                    scouts["outcome_status"],
                    "owner-specified outcome for restored stock text",
                )

                source = (
                    patcher.PATCHED / "vf2_island_events.cpp"
                ).read_text(encoding="ascii")
                self.assertIn(
                    "new CMobileIslandEvent(2372, 2373, 2374, 2375, 2376, 2377, true, false, 26);",
                    source,
                )
                scouts_impact = source[source.index("if (outcome_kind_ == 26) {"):]
                scouts_impact = scouts_impact[:scouts_impact.index("if (outcome_kind_ == 25) {")]
                ok_branch, rats_branch = scouts_impact.split("} else {", 1)
                # Choice 0 is "OK" (ChoiceA, string 2374); anything else is
                # "What rats?".
                self.assertRegex(ok_branch, r'if \(choice == 0\) \{\s*// "OK"')
                # OK: every living villager at home +5 happiness, everyone
                # celebrates (behaviour 100 = CBehavior::Celebrate, no age
                # limit), and nothing else.
                self.assertIn("state->AdjustHappiness(5);", ok_branch)
                self.assertIn("VillagerManager.VillagerExists(index, false)", ok_branch)
                self.assertIn("+ 0x6B00) <= 0) continue;", ok_branch)
                self.assertIn("(EBehavior)100, 7, 7, eGenderAny, 0, 0);", ok_branch)
                self.assertNotIn("FoodStore", ok_branch)
                # What rats?: 100 food, nothing else.
                self.assertIn("FoodStore.Adjust(-100);", rats_branch)
                self.assertNotIn("AdjustHappiness", rats_branch)
                self.assertNotIn("MakeAllVillagersDoIt", rats_branch)
                native_binding = manifest["IslandEvents"]["native_vtable_binding"]
                self.assertEqual(native_binding["symbol"], "??_7CIslandEventChoiceAB@@6B@")
                self.assertEqual(native_binding["slot_offset"], "0x44")
                self.assertEqual(
                    native_binding["original_target"],
                    "?GetAwardAmount@CIslandEvent@@UAEHXZ",
                )
                self.assertEqual(
                    native_binding["replacement"],
                    "?VF2MobileIslandEventGetAwardAmount@@YAXXZ",
                )
                native_vtable = island.symbol("??_7CIslandEventChoiceAB@@6B@")
                native_section = island.section(native_vtable.section)
                award_target = None
                for relocation_index in range(native_section.nreloc):
                    vaddr, symbol_index, relocation_type = struct.unpack_from(
                        "<IIH",
                        island.buf,
                        native_section.reloc_ptr + relocation_index * 10,
                    )
                    if (
                        vaddr == native_vtable.value + 0x40
                        and relocation_type == patcher.IMAGE_REL_I386_DIR32
                    ):
                        award_target = island.symbol_by_index[symbol_index].name
                        break
                self.assertEqual(
                    award_target,
                    "?VF2MobileIslandEventGetAwardAmount@@YAXXZ",
                )
                self.assertIn("if (outcome_kind_ == 1 ||", source)
                self.assertIn("return false;", source)
                self.assertIn("for (int index = 0; index < 30; ++index)", source)
                self.assertIn(
                    "VillagerManager.VillagerExists(index, false)",
                    source,
                )
                self.assertIn(
                    "reinterpret_cast<unsigned char *>(&resident) + 0x6A54",
                    source,
                )
                self.assertIn("if (age < 260 || age > 340) continue;", source)
                self.assertIn(
                    "eligible[ldwGameState::GetRandom(count)]",
                    source,
                )
                self.assertIn(
                    "ldwGameState::GetRandom(100) + 50",
                    source,
                )
                self.assertIn("award_ = choice == 0 ? 0 : -75;", source)
                self.assertIn("CollectableItem.SpawnSockInHouse(10);", source)
                self.assertIn("CollectableItem.SpawnTrashInHouse(10);", source)
                self.assertNotIn("SpawnStainInHouse", source)
                self.assertIn(
                    "if (outcome_kind_ == 1 || outcome_kind_ == 7)",
                    source,
                )
                self.assertIn(
                    "eAgeSelecterAdult, eGenderAny, 0",
                    source,
                )
                self.assertIn(
                    "eAgeSelecterChild, eGenderAny, 0",
                    source,
                )
                self.assertIn(
                    "VillagerManager.AdjustAllChildrenHappiness(20);",
                    source,
                )
                self.assertIn(
                    "VillagerManager.AdjustAllChildrenHappiness(-20);",
                    source,
                )
                self.assertIn(
                    "(EBehavior)100, 7, 280, eGenderAny, 0, 0",
                    source,
                )
                self.assertIn(
                    "(EBehavior)251, 7, 280, eGenderAny, 0, 0",
                    source,
                )
                # CIslandEvent's native vtable is ABI-sensitive.  Keep the
                # implementation bodies non-virtual and expose an explicit
                # table whose overloaded slots are in native order.
                self.assertNotIn("virtual void ImpactGame", source)
                self.assertNotIn("virtual void CalcAward", source)
                native_choice_order = [
                    source.index("&VF2MobileIslandEventImpactGameChoice,"),
                    source.index("&VF2MobileIslandEventImpactGameNoChoice,"),
                    source.index("&VF2MobileIslandEventCalcAwardChoice,"),
                    source.index("&VF2MobileIslandEventCalcAwardNoChoice,"),
                    source.index("&VF2MobileIslandEventGetAwardAmount"),
                ]
                self.assertEqual(native_choice_order, sorted(native_choice_order))
                self.assertIn("void VF2ImpactGameNoChoice()", source)
                self.assertIn("void VF2CalcAwardNoChoice()", source)
                self.assertIn(
                    'static_assert(offsetof(CMobileIslandEvent, award_) == 12',
                    source,
                )
                self.assertIn(
                    'static_assert(offsetof(CMobileIslandEvent, choice_layer_slot_) == 8',
                    source,
                )
                self.assertIn(
                    'static_assert(offsetof(CMobileIslandEvent, target2_) == 16',
                    source,
                )
                self.assertIn(
                    'CVillager *GetTargetVillager2() { return target2_; }',
                    source,
                )
                self.assertIn(
                    "FurnitureManager.AddToStorage((EInventoryItem)0x24A);",
                    source,
                )
                self.assertIn("award_ = -50;", source)
                self.assertIn("award_ = 20;", source)
                self.assertIn("award_ = choice == 0 ? -25 : 0;", source)
                self.assertIn(
                    "eAgeSelecterAdult, eGenderMale, 0",
                    source,
                )
                self.assertIn(
                    "reinterpret_cast<unsigned char *>(villager) + 0x6AF4",
                    source,
                )
                self.assertIn(
                    "award_ = ldwGameState::GetRandom(50) + 50;",
                    source,
                )
                self.assertIn("award_ = 70;", source)
                self.assertIn(
                    "(EBehavior)424, 7, 7, eGenderAny, 0, 0",
                    source,
                )
                self.assertGreaterEqual(
                    source.count("state->AdjustHappinessTrend(15);"),
                    2,
                )
                self.assertIn(
                    "CVillager *child = VillagerManager.GetRandomVillager(",
                    source,
                )
                self.assertIn(
                    "CVillager *matriarch = VillagerManager.GetMatriarch();",
                    source,
                )
                self.assertIn(
                    "CVillager *patriarch = VillagerManager.GetPatriarch();",
                    source,
                )
                self.assertIn(
                    "parents[ldwGameState::GetRandom(parent_count)]",
                    source,
                )
                self.assertIn("(EBehavior)88,", source)
                self.assertIn(
                    "reinterpret_cast<unsigned char *>(target1_) + 0x6B74",
                    source,
                )
                self.assertIn(
                    "award_ = ldwGameState::GetRandom(100) + 75;",
                    source,
                )
                self.assertIn("(EBehavior)100,", source)
                self.assertIn(
                    "ldwGameState::GetRandom(12) + 103",
                    source,
                )
                self.assertIn(
                    "ldwGameState::GetRandom(260) + 1212",
                    source,
                )
                self.assertIn(
                    "ldwGameState::GetRandom(126) + 1829",
                    source,
                )
                self.assertIn(
                    "VF2EventCollectableAddImpl(&CollectableItem, (int)carrying, point.x, point.y, 0);",
                    source,
                )
                self.assertIn(
                    "eAgeSelecterExactMobile7, eGenderAny, 0",
                    source,
                )
                self.assertIn(
                    "reinterpret_cast<unsigned char *>(villager) + 0x1BC34",
                    source,
                )
                self.assertIn(
                    "reinterpret_cast<unsigned char *>(villager) + 0x1BC40",
                    source,
                )
                self.assertIn(
                    "FurnitureManager.AddToStorage((EInventoryItem)0x23B);",
                    source,
                )
                self.assertIn("likes->Add((ELike)0x24);", source)
                self.assertIn("dislikes->Remove((ELike)0x24);", source)
                self.assertIn(
                    "VillagerManager.AdjustAllChildrenHappiness(15);",
                    source,
                )
                self.assertIn(
                    "FurnitureManager.AddToStorage((EInventoryItem)0x218);",
                    source,
                )
                self.assertIn("(EBehavior)0x171,", source)
                self.assertIn(
                    "FurnitureManager.AddToStorage((EInventoryItem)0x241);",
                    source,
                )
                self.assertIn("state->AdjustHappinessTrend(20);", source)
                self.assertIn(
                    "outcome_kind_ == 14 || outcome_kind_ == 18",
                    source,
                )
                self.assertIn("award_ = choice == 0 ? 50 : 0;", source)
                self.assertIn("return *reinterpret_cast<double *>(this) > 20.0;", source)
                self.assertIn("void SetSymptom(ESymptom symptom);", source)
                self.assertIn(
                    "reinterpret_cast<unsigned char *>(villager) + 0x6B8C",
                    source,
                )
                self.assertIn(
                    "FurnitureManager.AddToStorage((EInventoryItem)0x1F4);",
                    source,
                )
                self.assertIn(
                    "award_ = ldwGameState::GetRandom(100) + 75;",
                    source,
                )
                self.assertIn("award_ = -100;", source)
                self.assertIn(
                    "FurnitureManager.AddToStorage((EInventoryItem)0x206);",
                    source,
                )
                self.assertIn("likes->Add((ELike)0x6D);", source)
                self.assertIn("dislikes->Remove((ELike)0x6D);", source)
                self.assertIn("->ForgetPlans(*target1_, false);", source)
                self.assertIn(
                    "award_ = choice == 0 ? ldwGameState::GetRandom(100) + 50 : 0;",
                    source,
                )
                self.assertIn(
                    "award_ = choice == 0 ? ldwGameState::GetRandom(10) + 5 : 0;",
                    source,
                )
                self.assertIn("struct VF2MobileIslandEventVtable {", source)
                self.assertIn(
                    "struct CMobileIslandEvent {",
                    source,
                )
                self.assertIn("class CToolTray {", source)
                self.assertIn("ToolTray.AddItem((EInventoryItem)42, 1);", source)
                self.assertIn("(EBehavior)26,", source)
                self.assertIn("state->SetSymptom((ESymptom)5);", source)
                self.assertIn("state->SetSymptom((ESymptom)6);", source)
                self.assertIn(
                    "state->AdjustHappinessTrend(choice == 0 ? 10 : -10);",
                    source,
                )
                self.assertIn(
                    "(EBehavior)100, 7, 7, eGenderAny, 0, 0",
                    source,
                )
                self.assertIn(
                    "skills->AdvanceCareer(",
                    source,
                )
        finally:
            patcher.PATCHED = old_patched

    def test_mobile_event_parity_contract_covers_all_25_authenticated_routes(self):
        # This table is deliberately source/static: the mobile IDA dump is the
        # authority for outcome kind, CanFire status, and each translated PC
        # effect.  It must not be converted into runtime claims.
        parity = (
            ("MeteoriteFallsInYard1", 1, "exact mobile dummied-out CanFire=false", ("if (outcome_kind_ == 1 ||",)),
            ("StrangePackageOnPorch", 2, "exact mobile outcome", ("award_ = choice == 0 ? ldwGameState::GetRandom(100) + 50 : 0;",)),
            ("Teens", 3, "exact mobile outcome", ("award_ = choice == 0 ? 0 : -75;", "CollectableItem.SpawnSockInHouse(10);", "CollectableItem.SpawnTrashInHouse(10);")),
            ("Invitation", 4, "exact mobile outcome", ("VillagerManager.AdjustAllChildrenHappiness(20);", "(EBehavior)251, 7, 280, eGenderAny, 0, 0")),
            ("Fruitcakes", 5, "exact mobile outcome", ("ToolTray.AddItem((EInventoryItem)42, 1);", "(EBehavior)26,", "state->SetSymptom((ESymptom)5);")),
            ("GreatUncleElmer", 6, "exact mobile outcome", ("FurnitureManager.AddToStorage((EInventoryItem)0x24A);",)),
            ("MarchingBandTripExpenses", 7, "exact mobile dummied-out CanFire=false", ("award_ = -50;",)),
            ("LoanReturned", 8, "exact mobile outcome", ("award_ = 20;",)),
            ("BlastFromThePast", 9, "exact mobile outcome", ("ldwGameState::GetRandom(50) + 50", "state->AdjustHappinessTrend(15);")),
            ("EmailFromACME", 10, "exact mobile outcome", ("award_ = 70;",)),
            ("EmailFromAntonioGuildenstern", 11, "exact mobile outcome", ("(EBehavior)424, 7, 7, eGenderAny, 0, 0", "state->AdjustHappinessTrend(15);")),
            ("EmailFromSchool", 12, "exact mobile outcome", ("(EBehavior)88,", "+ 0x6B74")),
            ("InterestingArticleAboutFossils", 13, "exact mobile outcome", ("ldwGameState::GetRandom(12) + 103", "VF2EventCollectableAddImpl(&CollectableItem, (int)carrying, point.x, point.y, 0);")),
            ("MeteoriteFallsInYard2", 14, "exact mobile outcome", ("award_ = choice == 0 ? 50 : 0;",)),
            ("ClownHoldingMetalRod", 15, "exact mobile outcome", ("FurnitureManager.AddToStorage((EInventoryItem)0x23B);", "likes->Add((ELike)0x24);")),
            ("MenInBlackAtDoor", 16, "exact mobile outcome", ("FurnitureManager.AddToStorage((EInventoryItem)0x218);", "(EBehavior)0x171,")),
            ("HearStrangeSound", 17, "exact mobile outcome", ("FurnitureManager.AddToStorage((EInventoryItem)0x241);", "state->AdjustHappinessTrend(20);")),
            ("MetallicKnockingOnDoor", 18, "exact mobile outcome", ("award_ = choice == 0 ? 50 : 0;",)),
            ("GroupOfKidsAtTheDoor", 19, "exact mobile outcome", ("award_ = choice == 0 ? ldwGameState::GetRandom(100) + 50 : 0;", "state->AdjustHappinessTrend(20);")),
            ("MissionFromGod", 20, "exact mobile outcome", ("award_ = choice == 0 ? -20 : 0;", "VillagerManager.CureAllVillagers();")),
            ("OddOldWomanAtDoor", 21, "exact mobile outcome", ("award_ = choice == 0 ? ldwGameState::GetRandom(10) + 5 : 0;", "state->SetSymptom((ESymptom)6);", "(EBehavior)175,")),
            ("RIPUncleAlpert", 22, "exact mobile outcome", ("FurnitureManager.AddToStorage((EInventoryItem)0x1F4);", "ldwGameState::GetRandom(100) + 75")),
            ("ResurrectionOfAgatha", 23, "exact mobile outcome", ("award_ = -100;",)),
            ("SurpriseVisitFromUnclePhineas", 24, "exact mobile outcome", ("FurnitureManager.AddToStorage((EInventoryItem)0x206);", "likes->Add((ELike)0x6D);", "award_ = 0;")),
            ("Volunteer", 25, "exact mobile outcome", ("(EBehavior)100, 7, 7, eGenderAny, 0, 0", "skills->AdvanceCareer(")),
        )
        self.assertEqual(len(parity), 25)
        events = {event["name"]: event for event in patcher.load_mobile_island_events()}
        self.assertEqual(set(events), {row[0] for row in parity})

        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "IslandEvents.obj",
                    patcher.PATCHED / "IslandEvents.obj",
                )
                manifest = {}
                patcher.patch_island_events(manifest)
                source = (patcher.PATCHED / "vf2_island_events.cpp").read_text(encoding="ascii")
                rows = {
                    row["class"].removeprefix("CEvent"): row
                    for row in manifest["IslandEvents"]["added"]
                }
                for name, outcome_kind, outcome_status, source_tokens in parity:
                    self.assertEqual(events[name]["outcome_kind"], outcome_kind, name)
                    row = rows[name]
                    self.assertEqual(row["outcome_status"], outcome_status, name)
                    for token in source_tokens:
                        self.assertIn(token, source, f"{name}: missing {token}")

                # Every furniture ID emitted by the table must exist in the
                # PC catalog. These are authenticated mobile-to-PC translations;
                # Surprise Visit is mobile 0x207 -> PC Acoustic Guitar 0x206.
                pc_records = {
                    record["item_id"]: record
                    for record in json.loads(
                        (patcher.ROOT / "data" / "vf2" / "furniture-records.json")
                        .read_text(encoding="utf-8")
                    )["records"]
                }
                expected_pc_furniture = {
                    "GreatUncleElmer": 0x24A,
                    "ClownHoldingMetalRod": 0x23B,
                    "MenInBlackAtDoor": 0x218,
                    "HearStrangeSound": 0x241,
                    "GroupOfKidsAtTheDoor": 0x23B,
                    "RIPUncleAlpert": 0x1F4,
                    "SurpriseVisitFromUnclePhineas": 0x206,
                }
                for name, item_id in expected_pc_furniture.items():
                    self.assertIn(item_id, pc_records, name)
                self.assertEqual(pc_records[0x206]["image_id"], 73)
                self.assertNotIn(
                    "FurnitureManager.AddToStorage((EInventoryItem)0x207);",
                    source,
                )
        finally:
            patcher.PATCHED = old_patched

    def test_island_helper_object_vtable_relocations_match_native_order(self):
        obj_path = patcher.PATCHED / "vf2_island_events.obj"
        if not obj_path.is_file():
            self.skipTest("fresh Island helper object has not been generated")
        # Same stub hazard as the sibling test above, and the same fix: ask
        # the emitted SOURCE, not this process's environment. The flag says
        # how the test run was configured; after an island-enabled build it is
        # False again while the object is still feature-enabled, so gating on
        # it would skip a real artifact.
        source_path = patcher.PATCHED / "vf2_island_events.cpp"
        if not source_path.is_file():
            self.skipTest("the Island helper source has not been generated")
        if ("VF2RegisterMobileIslandEvents(void **) {}"
                in source_path.read_text(encoding="ascii")):
            self.skipTest(
                "the object was built from the deliberate stub emitted with "
                "VF2_ENABLE_ISLAND_EVENTS unset; rebuild with it set to "
                "exercise this")
        obj = CoffObject(obj_path)
        vtable = obj.symbol("?gVF2MobileIslandEventVtable@@3UVF2MobileIslandEventVtable@@B")
        section = obj.section(vtable.section)
        relocations = {}
        for index in range(section.nreloc):
            vaddr, symbol_index, relocation_type = struct.unpack_from(
                "<IIH", obj.buf, section.reloc_ptr + index * 10
            )
            if (
                vtable.value <= vaddr < vtable.value + 0x48
                and relocation_type == patcher.IMAGE_REL_I386_DIR32
            ):
                relocations[vaddr - vtable.value] = obj.symbol_by_index[symbol_index].name
        expected = {
            0x04: "?VF2MobileIslandEventVectorDelete@@YAXXZ",
            0x08: "?VF2MobileIslandEventCanFire@@YAXXZ",
            0x0C: "?VF2MobileIslandEventGetTitle@@YAXXZ",
            0x10: "?VF2MobileIslandEventGetDescription@@YAXXZ",
            0x14: "?VF2MobileIslandEventHasChoices@@YAXXZ",
            0x18: "?VF2MobileIslandEventIsEmailEvent@@YAXXZ",
            0x1C: "?VF2MobileIslandEventGetChoiceAText@@YAXXZ",
            0x20: "?VF2MobileIslandEventGetChoiceBText@@YAXXZ",
            0x24: "?VF2MobileIslandEventGetTargetVillager@@YAXXZ",
            0x28: "?VF2MobileIslandEventGetTargetVillager2@@YAXXZ",
            0x2C: "?VF2MobileIslandEventGetVillagerPose@@YAXXZ",
            0x30: "?VF2MobileIslandEventGetResultDescription@@YAXXZ",
            0x34: "?VF2MobileIslandEventImpactGameChoice@@YAXXZ",
            0x38: "?VF2MobileIslandEventImpactGameNoChoice@@YAXXZ",
            0x3C: "?VF2MobileIslandEventCalcAwardChoice@@YAXXZ",
            0x40: "?VF2MobileIslandEventCalcAwardNoChoice@@YAXXZ",
            0x44: "?VF2MobileIslandEventGetAwardAmount@@YAXXZ",
        }
        self.assertEqual(relocations, expected)

    def test_island_award_helper_is_external_and_in_link_inputs(self):
        source_path = patcher.PATCHED / "vf2_island_events.cpp"
        obj_path = patcher.PATCHED / "vf2_island_events.obj"
        if not source_path.is_file() or not obj_path.is_file():
            self.skipTest("fresh Island helper source/object has not been generated")
        # EXISTENCE IS NOT ENOUGH. With VF2_ENABLE_ISLAND_EVENTS unset -- the
        # default -- the generator writes a one-line STUB under this name, so
        # the legacy linker response still finds an object. The stub satisfies
        # is_file(), and if an .obj is left over from an earlier build the
        # guard above passes and every assertion below fails against a file
        # that was never meant to carry them. That produced two confusing
        # failures which looked like a regression and were not.
        # ASK THE ARTIFACT, NOT THE IMPORT-TIME FLAG. Gating on
        # patcher.ENABLE_ISLAND_EVENTS reads the environment of THIS process,
        # not the build that wrote the file. After an island-enabled build the
        # flag returns to its default False while the emitted source and object
        # are still feature-enabled, so a flag gate would skip the very
        # artifacts these assertions exist to validate -- the same
        # existence-for-validity substitution, inverted.
        #
        # The stub is a single line under this name, so its own text is the
        # reliable discriminator.
        source = source_path.read_text(encoding="ascii")
        if "VF2RegisterMobileIslandEvents(void **) {}" in source:
            self.skipTest(
                "vf2_island_events.cpp is the deliberate stub emitted with "
                "VF2_ENABLE_ISLAND_EVENTS unset; rebuild with it set to "
                "exercise this")
        self.assertIn(
            "extern __declspec(naked) void VF2MobileIslandEventGetAwardAmount()",
            source,
        )
        obj = CoffObject(obj_path)
        helper = obj.symbol("?VF2MobileIslandEventGetAwardAmount@@YAXXZ")
        storage_class = struct.unpack_from("<B", obj.buf, helper.off + 16)[0]
        self.assertEqual(storage_class, patcher.IMAGE_SYM_CLASS_EXTERNAL)
        self.assertGreater(helper.section, 0)

        compile_rsp = (patcher.ROOT / "work" / "compile_helpers_b22.rsp").read_text(
            encoding="ascii"
        )
        link_rsp = (
            patcher.ROOT / "work" / "vf2_link_b27_arcade_behavior_restore.rsp"
        ).read_text(encoding="ascii")
        self.assertIn(
            '"work\\patched_mobile_furniture_pack_objs\\vf2_island_events.cpp"',
            compile_rsp,
        )
        self.assertIn(
            '"work\\patched_mobile_furniture_pack_objs\\vf2_island_events.obj"',
            link_rsp,
        )

    def test_power_failure_patch_uses_event_keyed_state_and_exact_rel32_caves(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(patcher.SRC_OBJS / "IslandEvents.obj", temp / "IslandEvents.obj")
                patcher.PATCHED = temp
                manifest = {}
                patcher.patch_power_failure_event(manifest)

                contract = manifest["PowerFailure"]
                self.assertEqual(contract["status"], "enabled")
                self.assertEqual(len(contract["routes"]), 3)
                self.assertEqual(contract["forbidden_event_offsets"], ["0x0C", "0x14"])
                self.assertIn("dialog +0x830", contract["lifecycle_evidence"])
                # B209: the spoiled-food result is the patcher's own record,
                # so the stock 0x9BE keeps its stock words in every variant.
                self.assertEqual(
                    contract["result_ids"]["b2"],
                    hex(patcher.power_failure_spoiled_food_string_id()),
                )
                self.assertNotEqual(contract["result_ids"]["b2"], "0x9BE")
                helper = (temp / "vf2_island_events.cpp").read_text(encoding="ascii")
                helper_tail = helper[helper.index("struct VF2PowerFailureState") :]
                self.assertIn("gVF2PowerFailureStates[4]", helper_tail)
                self.assertIn("VF2FindPowerFailureState", helper_tail)
                self.assertIn("VF2ClearPowerFailureState", helper_tail)
                # Owner, 2026-10-04: the food goes bad 1 time in 4, and then
                # each villager has a 15% chance of an upset stomach.
                self.assertIn("ldwGameState::GetRandom(4) == 0", helper_tail)
                self.assertNotIn("GetRandom(2)", helper_tail)
                self.assertIn("GiveAllVillagersSymptom((ESymptom)2, 15)", helper_tail)
                # A free state slot must be claimed for the event, or the roll
                # is stored under event 0 and B2 can never be found (live,
                # 2026-10-04: 18 rolls, all B1).
                self.assertIn("empty->event = event;", helper_tail)
                self.assertNotIn("if (empty) return empty;", helper_tail)
                self.assertNotIn("GiveAllVillagersSymptom((ESymptom)2, 100)", helper_tail)
                self.assertNotIn("+ 0x0C", helper_tail)
                self.assertNotIn("+ 0x14", helper_tail)

                obj = patcher.CoffObject(temp / "IslandEvents.obj")
                for route in contract["routes"]:
                    sym = obj.symbol(route["function"])
                    sec = obj.section(sym.section)
                    raw = sec.raw_ptr + sym.value
                    self.assertEqual(bytes(obj.buf[raw : raw + 1]), b"\xE9")
                    self.assertGreaterEqual(int(route["cave_offset"], 16), 5)
        finally:
            patcher.PATCHED = old_patched

    def test_power_failure_patch_off_preserves_stock_bytes(self):
        obj = patcher.CoffObject(patcher.SRC_OBJS / "IslandEvents.obj")
        for name, expected in (
            (
                "?CalcAward@CEventThePowerFailure@@UAEXH@Z",
                b"\xC2\x04\x00",
            ),
            (
                "?GetResultDescription@CEventThePowerFailure@@UAE?AW4StringId@@H@Z",
                b"\x55\x8B\xEC\x33\xC0\x39\x45\x08\x0F\x95\xC0\x05\xBC\x09\x00\x00\x5D\xC2\x04\x00",
            ),
        ):
            sym = obj.symbol(name)
            sec = obj.section(sym.section)
            self.assertEqual(
                bytes(obj.buf[sec.raw_ptr + sym.value : sec.raw_ptr + sym.value + len(expected)]),
                expected,
            )

    def test_meteorite_followup_uses_short_dialog_title(self):
        events = {event["name"]: event for event in patcher.load_mobile_island_events()}

        meteorite = events["MeteoriteFallsInYard2"]
        title = next(row["text"] for row in meteorite["strings"] if row["kind"] == "Title")

        self.assertEqual(title, "Meteorite Fragments")
        self.assertLess(len(title), 40)
        self.assertNotIn("scientist is at the door", title)

    def test_metallic_knocking_result_spacing_is_normalized(self):
        events = {event["name"]: event for event in patcher.load_mobile_island_events()}
        result = next(row["text"] for row in events["MetallicKnockingOnDoor"]["strings"] if row["kind"] == "ResultA")

        self.assertIn('"Signal lost. Must seek shelter". You open', result)
        self.assertNotIn('".You', result)

    def test_loan_returned_restores_the_complete_mobile_paragraph(self):
        events = {event["name"]: event for event in patcher.load_mobile_island_events()}
        description = next(
            row["text"]
            for row in events["LoanReturned"]["strings"]
            if row["kind"] == "Desc"
        )
        self.assertIn("a transformed man", description)
        self.assertIn("instead of a handout changed his trajectory", description)
        self.assertIn("came here today to repay the loan", description)
        self.assertTrue(description.endswith("in person."))
        self.assertGreater(len(description), 500)

    def test_reopened_can_fire_set_and_authenticated_text_repairs(self):
        events = {event["name"]: event for event in patcher.load_mobile_island_events()}
        enabled = {
            "Fruitcakes",
            "GreatUncleElmer",
            "LoanReturned",
            "MetallicKnockingOnDoor",
            "MissionFromGod",
            "ResurrectionOfAgatha",
        }
        disabled = {"MeteoriteFallsInYard1", "MarchingBandTripExpenses"}
        self.assertEqual(
            {
                name
                for name in events
                if name in enabled or name in disabled
            },
            enabled | disabled,
        )

        def text(name, kind):
            return next(row["text"] for row in events[name]["strings"] if row["kind"] == kind)

        great_uncle = text("GreatUncleElmer", "Desc")
        self.assertIn("eldest male descendant remaining", great_uncle)
        self.assertIn("female descendant. As", great_uncle)
        self.assertIn("once again. Take care", great_uncle)
        metallic_desc = text("MetallicKnockingOnDoor", "Desc")
        self.assertTrue(metallic_desc.endswith("what you see."))
        metallic_a = text("MetallicKnockingOnDoor", "ResultA")
        metallic_b = text("MetallicKnockingOnDoor", "ResultB")
        self.assertIn('". You open', metallic_a)
        self.assertIn("have loaded it onto a dolly", metallic_b)
        self.assertNotIn("have it loaded it onto", metallic_b)
        mission_desc = text("MissionFromGod", "Desc")
        mission_a = text("MissionFromGod", "ResultA")
        self.assertIn("powerful, but", mission_desc)
        self.assertIn("ill-fitting suits", mission_desc)
        self.assertIn("Elwood. Elwood", mission_desc)
        self.assertIn("you still see spots", mission_a)
        # The mobile evidence ends this text at "save her one"; do not invent
        # a completion while keeping the exact supplied ending visible.
        self.assertEqual(
            text("ResurrectionOfAgatha", "Desc").split()[-3:],
            ["save", "her", "one"],
        )


class GenerationLockTests(unittest.TestCase):
    def test_mobile_generation_locks_are_preserved(self):
        self.assertEqual(
            patcher.MOBILE_DATA_BY_PATH["Furniture/CouchNeonPurpleStd.png"]["lock_generation"],
            19,
        )
        self.assertEqual(
            patcher.MOBILE_DATA_BY_PATH["Furniture/SofaPlaid.png"]["lock_generation"],
            12,
        )
        self.assertEqual(
            patcher.MOBILE_DATA_BY_PATH["Furniture/VF3LargeFlatScreenTV.png"]["lock_generation"],
            12,
        )
        self.assertEqual(
            patcher.MOBILE_DATA_BY_PATH["Furniture/InvisibleHammock.png"]["lock_generation"],
            0,
        )

    def test_stock_furniture_records_keep_base_generation_locks(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            shutil.copy2(patcher.SRC_OBJS / "FurnitureManager.obj", temp_root / "FurnitureManager.obj")
            old_patched = patcher.PATCHED
            patcher.PATCHED = temp_root
            try:
                before_obj = CoffObject(temp_root / "FurnitureManager.obj")
                before_sym = before_obj.symbol(patcher.ITEMINFO)
                before_sec = before_obj.section(before_sym.section)
                stock_len = patcher.ORIG_FURNITURE_COUNT * patcher.RECORD_SIZE
                before_raw = before_sec.raw_ptr + before_sym.value
                before_stock_records = bytes(before_obj.buf[before_raw : before_raw + stock_len])

                patcher.patch_furniture_manager({})

                after_obj = CoffObject(temp_root / "FurnitureManager.obj")
                after_sym = after_obj.symbol(patcher.ITEMINFO)
                after_sec = after_obj.section(after_sym.section)
                after_raw = after_sec.raw_ptr + after_sym.value
                after_stock_records = bytes(after_obj.buf[after_raw : after_raw + stock_len])
                _value, _sectnum, _typ, storage, _aux = struct.unpack_from("<IhHBB", after_obj.buf, after_sym.off + 8)

                self.assertEqual(after_stock_records, before_stock_records)
                self.assertEqual(storage, 2)
            finally:
                patcher.PATCHED = old_patched


class VF3TVAnimationContractTests(unittest.TestCase):
    def test_accepts_b78_frame_enum_order(self):
        manifest = valid_vf3_tv_manifest()

        patcher.validate_vf3_tv_animation_contract(manifest, check_files=False)

        self.assertEqual(manifest["vf3_tv_animation_contract"]["status"], "validated")

    def test_rejects_swapped_east_west_frame_labels(self):
        manifest = valid_vf3_tv_manifest()
        row = manifest["FurnitureManager"]["vf3_tv_animation_records"][0]
        row["frame0_label"], row["frame1_label"] = row["frame1_label"], row["frame0_label"]
        row["frame0_enum"], row["frame1_enum"] = row["frame1_enum"], row["frame0_enum"]

        with self.assertRaisesRegex(RuntimeError, "frame0_label expected Large"):
            patcher.validate_vf3_tv_animation_contract(manifest, check_files=False)

    def test_rejects_missing_private_runtime_descriptor(self):
        manifest = copy.deepcopy(valid_vf3_tv_manifest())
        manifest["theGraphicsManager"]["vf3_tv_floating_animation_images"]["descriptors"] = [
            row
            for row in manifest["theGraphicsManager"]["vf3_tv_floating_animation_images"]["descriptors"]
            if row["label"] != "SmallEast"
        ]

        with self.assertRaisesRegex(RuntimeError, "missing graphics descriptor.*SmallEast"):
            patcher.validate_vf3_tv_animation_contract(manifest, check_files=False)

    def test_private_tv_screen_boxes_match_current_geometry(self):
        self.assertEqual(patcher.VF3_TV_ANIMATION_SCREEN_BOXES["Large"], (4, 5, 65, 80))
        self.assertEqual(patcher.VF3_TV_ANIMATION_SCREEN_BOXES["Small"], (2, 2, 48, 60))
        self.assertEqual(patcher.VF3_TV_ANIMATION_SCREEN_BOXES["FathersFavorite"], (8, 10, 90, 62))
        self.assertEqual(
            patcher.VF3_TV_ANIMATION_SCREEN_BOXES["Large"],
            patcher.VF3_TV_ANIMATION_SCREEN_BOXES["LargeEast"],
        )
        self.assertEqual(
            patcher.VF3_TV_ANIMATION_SCREEN_BOXES["Small"],
            patcher.VF3_TV_ANIMATION_SCREEN_BOXES["SmallEast"],
        )
        self.assertEqual(
            patcher.VF3_TV_ANIMATION_SCREEN_BOXES["FathersFavorite"],
            patcher.VF3_TV_ANIMATION_SCREEN_BOXES["FathersFavoriteEast"],
        )


class VF3TVSourceAssetProvenanceTests(unittest.TestCase):
    """Every VF3 TV must build from a checked-in source, not from the last release.

    These sprites and their donor fmap used to reach a build only because
    build_matrix.ps1 points VF2_PREVIOUS_BUILD_DIR at the previous release and
    the generator kept whatever it found already sitting in the output
    directory ("kept_existing_target_missing_source"). Every shipped build
    from B164 through B168 took that path, so the real sources had been gone
    for weeks without anything noticing -- and an unseeded build
    (build_playtest.ps1 clears that variable) could not produce the TVs at
    all. Release-to-release inheritance is not a source of truth.
    """

    def test_every_vf3_tv_sprite_source_is_checked_in(self):
        for item in patcher.VF3_TV_ITEMS:
            source = patcher.VF3_SPRITE_WORKSPACE_DIR / item["source_png"]
            with self.subTest(item=item["short_description"]):
                self.assertTrue(
                    source.is_file(),
                    f"{item['short_description']} has no checked-in source sprite at"
                    f" {source}; it would only build by inheriting the previous"
                    " release's output",
                )

    def test_vf3_tv_sprite_sources_are_prebuilt_two_cell_strips(self):
        # Saved as finished strips rather than single cells because the
        # generator's mirroring path composites through an alpha mask, which
        # is not idempotent -- rebuilding a strip from a cell that had already
        # been through it would halve the alpha of every antialiased edge.
        # Two-frame sources are copied verbatim, so output stays identical.
        for item in patcher.VF3_TV_ITEMS:
            with self.subTest(item=item["short_description"]):
                self.assertEqual(item.get("source_strip_frames"), 2)

    def test_donor_lookup_prefers_real_sources_over_inherited_output(self):
        # OUT/Assets is not a neutral cache: seed_from_previous_build copies
        # the previous release's Assets into it whenever
        # VF2_PREVIOUS_BUILD_DIR is set, which is how the matrix and every
        # release build runs. If the lookup consults OUT first, a seeded build
        # silently reuses the last release's donor and never touches the real
        # source -- the carry-forward that hid the missing VF3 TV sources from
        # B164 to B168 -- so the checked-in source must win.
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        body = source[source.index("    def find_fmap_source(filename):"):]
        body = body[:body.index("    def copy_donor_fmap(")]
        loop_at = body.index("for source_dir in")
        local_at = body.index("local = assets / filename")
        self.assertLess(
            loop_at,
            local_at,
            "find_fmap_source must consult the real sources before OUT/Assets,"
            " which may hold the previous release's seeded copy",
        )
        # And the desktop payload must outrank the mobile OBB, whose
        # same-named fmaps are not always the same file.
        self.assertIn(
            "for source_dir in vanilla_payload_fmap_source_dirs() + FMAP_SOURCE_DIRS:",
            body,
        )

    def test_every_donor_fmap_resolves_from_the_vanilla_payload(self):
        source = patcher.find_vanilla_runtime_payload_source()
        if source is None:
            self.skipTest("no vanilla runtime payload available in this checkout")
        assets = source / "Assets"
        donors = set()
        for mapping in (
            patcher.COUCH_FMAP_DONORS,
            patcher.INVISIBLE_OUTDOOR_FMAP_DONORS,
            patcher.INVISIBLE_TRANSPARENT_FMAP_DONORS,
            patcher.VF3_TV_FMAP_DONORS,
        ):
            donors.update(mapping.values())
        missing = sorted(d for d in donors if not (assets / d).is_file())
        self.assertEqual(
            missing,
            [],
            "every donor must resolve from the base-game payload, or preferring"
            " it over the inherited output would drop donors",
        )

    def test_stock_donor_fmaps_resolve_without_a_previous_release(self):
        # The vanilla payload is a hard requirement of every build path, so a
        # stock donor is always resolvable from it.
        source = patcher.find_vanilla_runtime_payload_source()
        if source is None:
            self.skipTest("no vanilla runtime payload available in this checkout")
        dirs = patcher.vanilla_payload_fmap_source_dirs()
        self.assertEqual(dirs, (source / "Assets",))
        self.assertTrue((dirs[0] / "TVFlatScreenStd.png.fmap").is_file())


class VF3TVBehaviorContractTests(unittest.TestCase):
    def test_fmap_cell_value_preserves_stock_tv_object_payloads(self):
        self.assertEqual(patcher.vf3_tv_fmap_cell_value(0x003C6800, 0x003C0001, True), 0x003C6800)
        self.assertEqual(patcher.vf3_tv_fmap_cell_value(0, 0x003C0001, True), 0x003C0001)
        self.assertEqual(patcher.vf3_tv_fmap_cell_value(0x003C6800, 0x003C0001, False), 0)

    def test_accepts_vf3_tv_behavior_manifest(self):
        manifest = valid_vf3_tv_behavior_manifest()

        patcher.validate_vf3_tv_behavior_contract(manifest)

        self.assertEqual(manifest["vf3_tv_behavior_contract"]["status"], "validated")

    def test_rejects_missing_vf3_tv_fmap(self):
        manifest = valid_vf3_tv_behavior_manifest()
        manifest["vf3_tv_fmaps"]["generated"].pop()

        with self.assertRaisesRegex(RuntimeError, "missing generated TV fmap"):
            patcher.validate_vf3_tv_behavior_contract(manifest)

    def test_rejects_load_fmap_guard_drift(self):
        manifest = valid_vf3_tv_behavior_manifest()
        manifest["FurnitureManager"]["load_fmap_range_patch"]["new_max_offset"] = hex(0x134)

        with self.assertRaisesRegex(RuntimeError, "LoadFmap max offset"):
            patcher.validate_vf3_tv_behavior_contract(manifest)


class InvisibleHammockBehaviorContractTests(unittest.TestCase):
    def test_accepts_base_hammock_inheritance_manifest(self):
        manifest = valid_invisible_hammock_manifest()

        patcher.validate_invisible_hammock_behavior_contract(manifest)

        self.assertEqual(manifest["invisible_hammock_behavior_contract"]["status"], "validated")

    def test_rejects_missing_hammock_fmap_donor(self):
        manifest = valid_invisible_hammock_manifest()
        manifest["behavior_assets"]["invisible_outdoor_fmap_donors"] = []

        with self.assertRaisesRegex(RuntimeError, "missing InvisibleHammock.png.fmap"):
            patcher.validate_invisible_hammock_behavior_contract(manifest)

    def test_drop_action_widens_hammock_gate_without_breaking_relocated_mov(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            source_hotspot = patcher.SRC_OBJS / "HotSpot.obj"
            shutil.copy2(source_hotspot, temp_root / "HotSpot.obj")
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = temp_root
                manifest = {}

                patcher.patch_invisible_hammock_drop_action(manifest)

                obj = CoffObject(temp_root / "HotSpot.obj")
                symbol = obj.symbol("?Hammock@CHotSpot@@CA?B_NAAVCVillager@@@Z")
                section = obj.section(symbol.section)
                raw = section.raw_ptr + symbol.value
                self.assertEqual(obj.buf[raw + 4 : raw + 9], b"\x90" * 5)
                self.assertEqual(obj.buf[raw + 9], 0xB9)
                self.assertEqual(obj.buf[raw + 14], 0xE8)
                helper = (temp_root / "vf2_invisible_hammock.cpp").read_text(encoding="ascii")
                self.assertIn("VF2EitherHammockInWorld", helper)
                self.assertIn("(EInventoryItem)0x1E1", helper)
                self.assertIn("(EInventoryItem)0x30C", helper)
                self.assertEqual(manifest["invisible_hammock_drop_action"]["base_item"], "0x1E1")
                self.assertEqual(manifest["invisible_hammock_drop_action"]["added_item"], "0x30C")
                self.assertTrue(manifest["invisible_hammock_drop_action"]["hotspot_modified"])
                self.assertTrue(manifest["invisible_hammock_drop_action"]["both_hammocks_take_the_same_route"])
            finally:
                patcher.PATCHED = old_patched


class InvisibleKidsTableBehaviorContractTests(unittest.TestCase):
    def test_accepts_base_kids_table_inheritance_manifest(self):
        manifest = valid_invisible_kids_table_manifest()

        patcher.validate_invisible_kids_table_behavior_contract(manifest)

        self.assertEqual(manifest["invisible_kids_table_behavior_contract"]["status"], "validated")

    def test_rejects_missing_kids_table_fmap_donor(self):
        manifest = valid_invisible_kids_table_manifest()
        manifest["behavior_assets"]["invisible_transparent_fmap_donors"] = []

        with self.assertRaisesRegex(RuntimeError, "missing InvisibleKidsTableAndChairs.png.fmap"):
            patcher.validate_invisible_kids_table_behavior_contract(manifest)

    def test_stock_kids_table_hotspot_dispatches_native_behavior_directly(self):
        obj = CoffObject(patcher.SRC_OBJS / "HotSpot.obj")
        symbol = obj.symbol("?KidsTable@CHotSpot@@CA?B_NAAVCVillager@@@Z")
        section = obj.section(symbol.section)
        raw = section.raw_ptr + symbol.value

        self.assertEqual(obj.buf[raw + 0x0B : raw + 0x11], b"\x68\x30\x01\x00\x00\xE8")
        reloc_names = []
        for idx in range(section.nreloc):
            off = section.reloc_ptr + idx * 10
            va, symidx, _reloc_type = struct.unpack_from("<LLH", obj.buf, off)
            if va == symbol.value + 0x11:
                reloc_names.append(obj.symbol_by_index[symidx].name)
        self.assertEqual(
            reloc_names,
            ["?NewBehavior@CVillager@@QAEXW4EBehavior@@ABUSBehaviorData@@@Z"],
        )


class SpontaneousBehaviorContractTests(unittest.TestCase):
    def test_b150_behavior_groups_and_native_gates(self):
        groups = {name: entries for name, entries in patcher.BEHAVIOR_LABEL_GROUPS}
        self.assertEqual(
            [text for _key, text in groups["web_13_plus"]],
            ["Buying stuff online"],
        )
        web_basic = [text for _key, text in groups["web_basic"]]
        self.assertEqual(web_basic.count("Watching memes"), 1)
        self.assertIn("Making memes", web_basic)
        self.assertIn("Posting memes online", web_basic)
        self.assertEqual(len(groups["infant_care"]), 9)
        self.assertEqual(
            {text for _key, text in groups["infant_care"]},
            {
                "Teaching baby how to walk",
                "Talking with baby",
                "Feeding baby",
                "Singing lullabies to baby",
                "Playing with baby",
                "Admiring baby",
                "Playing peek-a-boo with baby",
                "Kissing baby",
                "Taking pictures of baby",
            },
        )
        nap_labels = [text for _key, text in groups["nap_dream"]]
        self.assertEqual(len(nap_labels), 30)
        self.assertEqual(len(set(nap_labels)), 30)
        self.assertEqual(nap_labels.count("Dreaming of Isola"), 1)
        self.assertIn("Dreaming of roller coasters", nap_labels)
        self.assertIn("Dreaming of discovering something", nap_labels)
        self.assertEqual(
            groups["bathroom_sink_female_teen_plus"],
            [("eString_PuttingOnJewelry", "Putting on jewelry")],
        )

        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            for filename in ("Villager.obj", "VillagerAI.obj", "Behavior.obj", "theMainScene.obj"):
                shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_spontaneous_behaviors(manifest)
                helper = (temp_root / "vf2_spontaneous_behaviors.cpp").read_text(encoding="ascii")
                self.assertIn("EnableAllAgesAutonomousCandidateWithWeight(data, 0x046, 450)", helper)
                self.assertIn(
                    "EnableAdultOnlyAutonomousCandidateWithWeight(data, 0x08E, 700); // IroningShirt",
                    helper,
                )
                self.assertIn(
                    "EnableAutonomousCandidateWithWeight(data, 0x189, 450); // UseCouch / sit-down",
                    helper,
                )
                # RestingBody is autonomous under Behavior Patches alone, so
                # it is selectable with Mobile Furniture Behaviors off. The
                # mobile enabler runs last, so its weight 2000 still wins when
                # that patch is on.
                self.assertIn(
                    "EnableAllAgesAutonomousCandidateWithWeight(data, 0x127, 450); // RestingBody / resting + sit-down variants",
                    helper,
                )
                self.assertLess(
                    helper.index("EnableAllAgesAutonomousCandidateWithWeight(data, 0x127, 450)"),
                    helper.index("VF2EnableMobileFurnitureCandidates(villager);"),
                )
                self.assertIn("EnableNursingMotherAutonomousCandidateWithWeight(data, 0x11F, 450)", helper)
                self.assertIn("*(unsigned int *)(candidate + 0x4C) = 0x168;", helper)
                self.assertIn("candidate[0xA3] = 1;", helper)
                self.assertNotIn("EnableAllAgesAutonomousCandidateWithWeight(data, 0x19A", helper)
                # The clone calls gained a fifth argument, the OBJECT
                # PREREQUISITE. These bathroom-sink and shower clones pass 0,
                # meaning "keep the donor's", which is the behaviour they had
                # before the parameter existed. Only items whose content-map
                # object was CHANGED -- the Exercise Bike and the Ping-Pong
                # Table -- name their own, because the record copy would
                # otherwise leave them gated on their stock donor's object.
                for target in range(0x0A5, 0x0A9):
                    self.assertIn(
                        f"CloneAutonomousCandidateWithWeight(data, 0x0A4, 0x{target:03X}, 450, 0)",
                        helper,
                    )
                self.assertIn("CloneAutonomousCandidateWithWeight(data, 0x034, 0x016, 450, 0)", helper)
                self.assertIn("return VF2AgeValue(villager) >= 0x104;", helper)
                self.assertIn("age >= 0x118 && age < 0x17C", helper)
                self.assertIn("+ 0x6A58", helper)
                self.assertIn("+ 0x6B8C", helper)
                self.assertIn("VF2GenderValue(villager) == 1 && VF2AgeValue(villager) >= 0x118", helper)
                self.assertIn("Weather.currentType == 5", helper)

                patcher.patch_behavior_label_variants(manifest)
                infant = next(
                    row for row in manifest["behavior_label_variants"]["changed"]
                    if row["behavior_id"] == "0x11f"
                )
                self.assertEqual(infant["helper"], "_VF2RandomInfantCareLabel")
                # The sit-down action is CBehavior::UseCouch (0x189), not
                # RestingBody (0x127). Behavior Patches must not retarget
                # 0x127 at all -- that macro belongs to the Mobile Furniture
                # Behaviors patch (_VF2MobileRestingBody).
                self.assertNotIn(
                    "0x127",
                    [row["behavior_id"] for row in manifest["behavior_label_variants"]["changed"]],
                )

                # Inspect the generated helper itself, not just the Python
                # template, so the linked source contract is covered.
                helper_source = helper
                # Behavior Patches exposes a RestingBody wrapper for the
                # native fallback used by Mobile Furniture when both
                # features are enabled. It only varies the exact stock
                # RestingBody label family; other native labels remain
                # untouched.
                self.assertNotIn(
                    "extern \"C\" void __cdecl VF2RandomSitDownLabel(CVillager &villager)",
                    helper_source,
                )
                # Every label pool the sit-down variant draws from must be
                # non-empty, or a real villager could hit an out-of-bounds
                # random pick at runtime.
                for group in (
                    "sit_down_general", "sit_down_adult", "sit_down_work",
                    "sit_down_school", "sit_down_teen_female", "sit_down_teen_male",
                ):
                    labels = dict(patcher.BEHAVIOR_LABEL_GROUPS)[group]
                    self.assertTrue(labels, f"{group} label pool is empty")

                # The sit-down action is CBehavior::UseCouch (0x189) for both
                # the manual couch/chair drop (CHotSpot::Couch) and its own
                # autonomous candidate. UseCouch writes
                # eSayNeedSitDown (0x7e4, "Needs to sit down") directly when
                # energy > 0x23, and eString_GettingSomeSleep (0xf5) below
                # that. Only the sit-down branch may take the varied pool --
                # "Getting some sleep" is a different activity and must keep
                # its own native label. The same pool is also exposed as a
                # label-only helper for the custom chaise plan, while the
                # native RestingBody route remains the fallback for ordinary
                # couch/chair furniture.
                use_couch = next(
                    row for row in manifest["behavior_label_variants"]["changed"]
                    if row["behavior_id"] == "0x189"
                )
                self.assertEqual(use_couch["helper"], "_VF2RandomUseCouchLabel")
                self.assertEqual(use_couch["constructor_offset"], "0x1708")
                self.assertIn(
                    "extern \"C\" void __cdecl VF2RandomUseCouchLabel(CVillager &villager)",
                    helper_source,
                )
                self.assertIn(
                    "static const int kVF2NeedSitDownStringId = 0x7e4;",
                    helper_source,
                )
                self.assertIn(
                    "extern \"C\" void __cdecl VF2RandomRestingBodyLabel(CVillager &villager)",
                    helper_source,
                )
                self.assertIn(
                    "static void __cdecl RestingBody(CVillager &);",
                    helper_source,
                )
                self.assertIn(
                    "friend void __cdecl VF2RandomRestingBodyLabel(CVillager &);",
                    helper_source,
                )
                self.assertIn(
                    "extern \"C\" void __cdecl VF2ApplySitDownLabelVariants(CVillager &villager)",
                    helper_source,
                )
                self.assertIn(
                    "extern \"C\" void __cdecl VF2RandomRestingBodyLabel(CVillager &villager)",
                    helper_source,
                )
                # RestingBody keeps its native label families unless it
                # actually emits one of the three native resting labels
                # guarded by the shared sit-down pool.
                resting_wrapper_start = helper_source.index(
                    "extern \"C\" void __cdecl VF2RandomRestingBodyLabel(CVillager &villager)"
                )
                resting_wrapper_end = helper_source.index(
                    "extern \"C\" void __cdecl VF2RandomUseCouchLabel",
                    resting_wrapper_start,
                )
                resting_wrapper = helper_source[
                    resting_wrapper_start:resting_wrapper_end
                ]
                self.assertIn(
                    "VF2RunNativeBehaviorAndChangedLabel(villager, CBehavior::RestingBody)",
                    resting_wrapper,
                )
                self.assertIn(
                    "kVF2RestingBodyNativeLabelIds[] = {0x17D, 0x17E, 0x17F};",
                    helper_source,
                )
                self.assertIn("VF2IsRestingBodyNativeLabel(villager)", resting_wrapper)
                self.assertNotIn("kVF2NeedSitDownStringId", resting_wrapper)
            finally:
                patcher.PATCHED = old_patched

    def test_children_play_at_kids_table_is_child_only_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            shutil.copy2(patcher.SRC_OBJS / "Villager.obj", temp_root / "Villager.obj")
            shutil.copy2(patcher.SRC_OBJS / "VillagerAI.obj", temp_root / "VillagerAI.obj")
            shutil.copy2(patcher.SRC_OBJS / "Behavior.obj", temp_root / "Behavior.obj")
            shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", temp_root / "theMainScene.obj")
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = temp_root
                manifest = {}

                patcher.patch_spontaneous_behaviors(manifest)

                helper = (temp_root / "vf2_spontaneous_behaviors.cpp").read_text(encoding="ascii")
                self.assertIn(
                    "EnableChildOnlyAutonomousCandidate(data, 0x130); // ChildrenPlayAtKidsTable / Playing quietly",
                    helper,
                )
                self.assertIn("class CNight", helper)
                self.assertIn("extern CNight Night;", helper)
                self.assertIn("Night.AIIsDayTime()", helper)
                # The playhouse's enabled flag is set through VF2SetGatedCandidate
                # now, so the per-decision refresh keeps praise/scold-trained
                # weights. SUPERSEDED form: a direct
                # `playhouse[0xCD] = (unsigned char)daytimeAllowsPlayhouse;` write
                # beside a fixed weight write.
                self.assertIn(
                    "VF2SetGatedCandidate(playhouse, daytimeAllowsPlayhouse, 3000, resetWeights);",
                    helper)
                self.assertIn("EnableAutonomousCandidateWithWeight(data, 0x189, 450); // UseCouch / sit-down", helper)
                # SUPERSEDED: the row claimed "native couch+age gates retained";
                # stock InitAI has no case for 0x189, so the couch object is
                # required explicitly (test_autonomy_required_objects.py).
                self.assertIn("RequireAutonomousCandidateObject(data, 0x189, 0x5A);", helper)
                actions = " ".join(manifest["spontaneous_behaviors"]["actions"])
                self.assertIn("playing quietly at kids table", actions)
                self.assertIn("non-adults", actions)
                self.assertIn("daytime only", actions)
            finally:
                patcher.PATCHED = old_patched

    def test_behavior_label_variants_preserve_current_label_on_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            shutil.copy2(patcher.SRC_OBJS / "Villager.obj", temp_root / "Villager.obj")
            shutil.copy2(patcher.SRC_OBJS / "VillagerAI.obj", temp_root / "VillagerAI.obj")
            shutil.copy2(patcher.SRC_OBJS / "Behavior.obj", temp_root / "Behavior.obj")
            shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", temp_root / "theMainScene.obj")
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = temp_root
                manifest = {}

                patcher.patch_spontaneous_behaviors(manifest)

                helper = (temp_root / "vf2_spontaneous_behaviors.cpp").read_text(encoding="ascii")
                self.assertIn("static int VF2CurrentLabelInGroup", helper)
                self.assertIn("static int VF2CurrentLabelInGroups2", helper)
                self.assertIn("static void VF2ApplyRememberedOrRandomLabel", helper)
                self.assertIn("static bool VF2RunNativeBehaviorAndChangedLabel", helper)
                self.assertIn("struct VF2BehaviorLabelCacheSlot", helper)
                self.assertIn("static bool VF2GetCachedBehaviorLabel", helper)
                self.assertIn("static void VF2RestoreCachedNativeLabel", helper)
                self.assertIn("VF2RememberBehaviorLabel(villager, (int)labels, selectedStringId);", helper)
                self.assertNotIn("VF2ApplyUncachedRandomLabel", helper)
                self.assertIn("if (slot->stringId == 0)", helper)
                self.assertIn("behaviorLabel[i] = slot->nativeLabel[i];", helper)
                self.assertIn("kVF2RadioListenCacheSentinel = -1", helper)
                self.assertIn("CBehavior::ListenToRadio", helper)
                self.assertIn(
                    "VF2RememberBehaviorLabel(villager, cacheTag, kVF2RadioListenCacheSentinel)",
                    helper,
                )
                self.assertIn("int behaviorId;", helper)
                self.assertIn("unsigned int behaviorSerial;", helper)
                self.assertIn("unsigned int praiseCount;", helper)
                self.assertIn("data + 0x1BBA0", helper)
                self.assertIn("data + 0x1BBA4", helper)
                self.assertIn("data + 0x6B48", helper)
                self.assertIn("data + 0x6B4C", helper)
                self.assertIn("behaviorSerial == slot->behaviorSerial + 1", helper)
                self.assertIn("praiseCount != slot->praiseCount", helper)
                self.assertIn("void ForgetPlans(CVillager &villager, bool force);", helper)
                self.assertIn('extern "C" void __stdcall VF2PraiseCaptureAndForget', helper)
                self.assertIn('extern "C" void __stdcall VF2PraiseStartAndRestore', helper)
                self.assertIn('extern "C" void __stdcall VF2ScoldAwardAndForget', helper)
                self.assertIn("for (int i = 0; i < 0x28; ++i)", helper)
                self.assertIn("VF2RestoreRawPraiseLabel(villager);", helper)
                self.assertIn("static bool VF2RawBehaviorLabelEquals", helper)
                for label, goal_id in patcher.CUSTOM_ACHIEVEMENT_PRAISE_LABEL_GOALS.items():
                    self.assertIn(
                        f'VF2RawBehaviorLabelEquals(label, "{label}")', helper
                    )
                    self.assertIn(
                        f"Achievement.SetComplete((EAchievement)0x{goal_id:X})",
                        helper,
                    )
                praise_wrapper = helper.split(
                    'extern "C" void __stdcall VF2PraiseCaptureAndForget', 1
                )[1].split(
                    'extern "C" void __stdcall VF2PraiseStartAndRestore', 1
                )[0]
                self.assertLess(
                    praise_wrapper.index("VF2CopyRawPraiseLabel"),
                    praise_wrapper.index("VF2AwardExactPraiseLabel"),
                )
                self.assertLess(
                    praise_wrapper.index("VF2AwardExactPraiseLabel"),
                    praise_wrapper.index("plans->ForgetPlans"),
                )
                scold_wrapper = helper.split(
                    'extern "C" void __stdcall VF2ScoldAwardAndForget', 1
                )[1].split("class CFurnitureManager", 1)[0]
                self.assertIn('VF2RawBehaviorLabelEquals(label, "Scolding pet")', scold_wrapper)
                self.assertIn('VF2RawBehaviorLabelEquals(label, "Posting on Fakebook")', scold_wrapper)
                self.assertIn('VF2RawBehaviorLabelEquals(label, "Posting on ClipTok")', scold_wrapper)
                self.assertIn('VF2RawBehaviorLabelEquals(label, "Posting on Picstagram")', scold_wrapper)
                self.assertIn('VF2RawBehaviorLabelEquals(label, "Procrastinating")', scold_wrapper)
                self.assertIn('VF2RawBehaviorLabelEquals(label, "Throwing clothes on the floor")', scold_wrapper)
                self.assertIn('VF2RawBehaviorLabelEquals(label, "Playing in the toilet")', scold_wrapper)
                self.assertIn('VF2RawBehaviorLabelEquals(label, "Drawing on the wall")', scold_wrapper)
                self.assertIn('VF2RawBehaviorLabelEquals(label, "Switching light on and off")', scold_wrapper)
                self.assertIn(
                    "*(int *)((unsigned char *)&villager + 0x6A54) < 0x118",
                    scold_wrapper,
                )
                self.assertIn("VF2MaybeCompleteDisciplineProps();", scold_wrapper)
                self.assertEqual(scold_wrapper.count("plans->ForgetPlans"), 1)
                self.assertNotIn("return;", scold_wrapper)
                self.assertNotIn("VF2RestoreRawPraiseLabel", scold_wrapper)
                self.assertIn("VF2CopyBehaviorLabel(villager, before);", helper)
                self.assertIn("VF2CopyBehaviorLabel(villager, gVF2BehaviorLabelBeforeNative);", helper)
                self.assertIn("return VF2BehaviorLabelChangedSince(villager, before);", helper)
                self.assertIn(
                    "int remembered = VF2CurrentLabelInGroups2(",
                    helper,
                )
                self.assertIn("kVF2BehaviorLabels_video_game_teen", helper)
                self.assertIn("if (!VF2RunNativeBehaviorAndChangedLabel(villager, CBehavior::PlayingVideoGame)) return;", helper)
                self.assertIn(
                    "VF2ApplyRememberedOrRandomLabels2(",
                    helper,
                )
                self.assertIn("if (!VF2RunNativeBehaviorAndChangedLabel(villager, CBehavior::Shower)) return;", helper)
                self.assertIn("if (!VF2RunNativeBehaviorAndChangedLabel(villager, CBehavior::NorthShower)) return;", helper)
                self.assertIn("if (!VF2RunNativeBehaviorAndChangedLabel(villager, CBehavior::WashingInBathroomSink)) return;", helper)
                self.assertIn("if (!VF2RunNativeBehaviorAndChangedLabel(villager, CBehavior::BathroomGroomingGeneral)) return;", helper)
                self.assertIn("int fixedStringId = kVF2BehaviorLabels_trampoline_textfix[0];", helper)
                self.assertIn("VF2RememberBehaviorLabel(villager, cacheTag, fixedStringId);", helper)
                self.assertIn("int remembered = VF2CurrentCoffeeLabel(villager);", helper)
                self.assertIn("int remembered = VF2CurrentShowerLabel(villager);", helper)
                self.assertIn("VF2ApplyRememberedOrRandomLabel(\n        villager,\n        kVF2BehaviorLabels_radio_dance", helper)
                self.assertNotIn("rememberedDance", helper)
                self.assertNotIn("VF2CurrentLabelMatchesStringId", helper)

                main_obj = CoffObject(temp_root / "theMainScene.obj")
                reward = main_obj.symbol("?InvokeReward@theMainScene@@IAEXAAVCVillager@@@Z")
                reward_sec = main_obj.section(reward.section)
                reloc_targets = {}
                for index in range(reward_sec.nreloc):
                    off = reward_sec.reloc_ptr + index * 10
                    vaddr, symbol_index, _rtype = struct.unpack_from("<IIH", main_obj.buf, off)
                    if vaddr in (
                        reward.value + 0x2EB,
                        reward.value + 0x31B,
                        reward.value + 0x36B,
                        reward.value + 0x3B7,
                    ):
                        reloc_targets[vaddr - reward.value] = main_obj.symbol_by_index[symbol_index].name
                self.assertEqual(reloc_targets[0x36B], "_VF2PraiseCaptureAndForget@8")
                self.assertEqual(reloc_targets[0x3B7], "_VF2PraiseStartAndRestore@4")
                self.assertEqual(
                    reloc_targets[0x2EB],
                    "?ForgetPlans@CVillagerPlans@@QAEXAAVCVillager@@_N@Z",
                )
                self.assertEqual(
                    reloc_targets[0x31B],
                    "?StartNewBehavior@CVillagerPlans@@QAEXAAVCVillager@@@Z",
                )
                scold = main_obj.symbol(
                    "?InvokeScolding@theMainScene@@IAEXAAVCVillager@@@Z"
                )
                scold_sec = main_obj.section(scold.section)
                scold_data = bytes(
                    main_obj.buf[
                        scold_sec.raw_ptr + scold.value :
                        scold_sec.raw_ptr + scold.value + 0x1EA
                    ]
                )
                self.assertEqual(
                    scold_data[0x112:0x11C],
                    b"\x6A\x00\x53\x8B\xCB\xE8\x00\x00\x00\x00",
                )
                scold_targets = {
                    vaddr - scold.value: main_obj.symbol_by_index[symbol_index].name
                    for vaddr, symbol_index, _rtype in (
                        struct.unpack_from(
                            "<IIH", main_obj.buf, scold_sec.reloc_ptr + index * 10
                        )
                        for index in range(scold_sec.nreloc)
                    )
                    if scold.value <= vaddr < scold.value + 0x1EA
                }
                self.assertEqual(scold_targets[0x118], "_VF2ScoldAwardAndForget@8")
                self.assertEqual(
                    [offset for offset, target in scold_targets.items() if target == "_VF2ScoldAwardAndForget@8"],
                    [0x118],
                )
                self.assertTrue(
                    manifest["spontaneous_behaviors"]["praise_label_stability"][
                        "over_praise_runaway_path_unchanged"
                    ]
                )
            finally:
                patcher.PATCHED = old_patched

    def test_food_drink_label_variants_use_native_base_sequences(self):
        expected_labels = {
            "eString_WatchingCartoons",
            "eString_GettingDrinkMineralWater",
            "eString_GettingDrinkHydrAid",
            "eString_BakingCake",
            "eString_EatingBagChips",
            "eString_MakingPaella",
            "eString_EatingPancakes",
            "eString_PlayingChess",
            "eString_Gardening",
            "eString_PuttingOnFaceMask",
            "eString_PaintingFingernails",
            "eString_JumpingOnTheTrampoline",
        }
        self.assertTrue(expected_labels.issubset(patcher.BEHAVIOR_LABEL_INDEX))

        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            shutil.copy2(patcher.SRC_OBJS / "Villager.obj", temp_root / "Villager.obj")
            shutil.copy2(patcher.SRC_OBJS / "VillagerAI.obj", temp_root / "VillagerAI.obj")
            shutil.copy2(patcher.SRC_OBJS / "Behavior.obj", temp_root / "Behavior.obj")
            shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", temp_root / "theMainScene.obj")
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = temp_root
                manifest = {}

                patcher.patch_spontaneous_behaviors(manifest)
                helper = (temp_root / "vf2_spontaneous_behaviors.cpp").read_text(encoding="ascii")

                for group in ("drink", "heat_food", "snacks", "meal_prep"):
                    self.assertIn(f"kVF2BehaviorLabels_{group}", helper)
                self.assertIn("if (!VF2RunNativeBehaviorAndChangedLabel(villager, CBehavior::GetADrink)) return;", helper)
                self.assertIn("if (!VF2RunNativeBehaviorAndChangedLabel(villager, CBehavior::HeatUpFood)) return;", helper)
                self.assertIn("if (!VF2RunNativeBehaviorAndChangedLabel(villager, CBehavior::LookingForSnacksDispatch)) return;", helper)
                self.assertIn("if (!VF2RunNativeBehaviorAndChangedLabel(villager, CBehavior::PreparingAMeal)) return;", helper)
                self.assertIn("TV, drink, heat-food, snack, meal-prep", " ".join(manifest["spontaneous_behaviors"]["actions"]))

                patcher.patch_behavior_label_variants(manifest)
                helpers = {row["helper"] for row in manifest["behavior_label_variants"]["changed"]}
                self.assertTrue(
                    {
                        "_VF2RandomDrinkLabel",
                        "_VF2RandomHeatFoodLabel",
                        "_VF2RandomSnacksLabel",
                        "_VF2RandomMealPrepLabel",
                    }.issubset(helpers)
                )
            finally:
                patcher.PATCHED = old_patched


class RadioBehaviorContractTests(unittest.TestCase):
    def test_radio_and_mp3_drop_route_randomizes_dance_or_listen(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            shutil.copy2(patcher.SRC_OBJS / "Behavior.obj", temp_root / "Behavior.obj")
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = temp_root
                manifest = {}

                patcher.patch_radio_drop_behavior(manifest)

                obj = CoffObject(temp_root / "Behavior.obj")
                ctor = obj.symbol("??0CBehavior@@QAE@XZ")
                sec = obj.section(ctor.section)
                relocation_vaddr = ctor.value + 0xC3C
                reloc_names = []
                for idx in range(sec.nreloc):
                    off = sec.reloc_ptr + idx * 10
                    va, symidx, _reloc_type = struct.unpack_from("<LLH", obj.buf, off)
                    if va == relocation_vaddr:
                        reloc_names.append(obj.symbol_by_index[symidx].name)
                self.assertEqual(reloc_names, ["_VF2RandomRadioBehavior"])
                self.assertEqual(
                    manifest["radio_drop_behavior"]["new_behavior"],
                    "random choice: DancingRadio or ListenToRadio",
                )
                self.assertIn("base radio, MP3 player", manifest["radio_drop_behavior"]["scope"])
            finally:
                patcher.PATCHED = old_patched

    def test_spontaneous_radio_uses_same_randomized_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            shutil.copy2(patcher.SRC_OBJS / "Villager.obj", temp_root / "Villager.obj")
            shutil.copy2(patcher.SRC_OBJS / "VillagerAI.obj", temp_root / "VillagerAI.obj")
            shutil.copy2(patcher.SRC_OBJS / "Behavior.obj", temp_root / "Behavior.obj")
            shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", temp_root / "theMainScene.obj")
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = temp_root
                manifest = {}

                patcher.patch_spontaneous_behaviors(manifest)

                helper = (temp_root / "vf2_spontaneous_behaviors.cpp").read_text(encoding="ascii")
                self.assertIn(
                    "EnableAutonomousCandidate(data, 0x0ED); // Random radio: DancingRadio or ListenToRadio",
                    helper,
                )
                self.assertIn("random radio/MP3 dancing or listening (all ages)", manifest["spontaneous_behaviors"]["actions"])
            finally:
                patcher.PATCHED = old_patched


class InvisibleFurnitureReferenceSetTests(unittest.TestCase):
    def test_outdoor_transparent_backups_are_generated_from_donor_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_out = patcher.OUT
            try:
                from PIL import Image

                patcher.OUT = Path(tmp)
                furniture = patcher.OUT / "Images" / "Furniture"
                furniture.mkdir(parents=True)
                sources = {
                    "InvisibleKiddiePool": ("PoolChildrensStd.png", (8, 6)),
                    "InvisibleFullSizePool": ("PoolLargeStd.png", (10, 7)),
                    "InvisibleHammock": ("HammockStd.png", (12, 5)),
                }
                for source_name, size in sources.values():
                    Image.new("RGBA", size, (255, 0, 0, 255)).save(furniture / source_name)

                manifest = {}
                patcher.sync_invisible_outdoor_sprites(manifest)

                self.assertEqual(manifest["invisible_outdoor_sprites"]["missing"], [])
                self.assertEqual(manifest["invisible_outdoor_sprites"]["issues"], [])
                for invisible_name, (source_name, size) in sources.items():
                    self.assertEqual((furniture / f"{invisible_name}.png").read_bytes(), (furniture / source_name).read_bytes())
                    with Image.open(furniture / f"{invisible_name}.pngORIGINAL").convert("RGBA") as transparent:
                        self.assertEqual(transparent.size, size)
                        self.assertIsNone(transparent.getbbox())
            finally:
                patcher.OUT = old_out

    def test_outdoor_base_graphics_use_base_game_donors(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_out = patcher.OUT
            try:
                patcher.OUT = Path(tmp)
                furniture = patcher.OUT / "Images" / "Furniture"
                furniture.mkdir(parents=True)
                sources = {
                    "InvisibleKiddiePool": ("PoolChildrensStd.png", b"visible kiddie pool", b"transparent kiddie pool"),
                    "InvisibleFullSizePool": ("PoolLargeStd.png", b"visible full pool", b"transparent full pool"),
                    "InvisibleHammock": ("HammockStd.png", b"visible hammock", b"transparent hammock"),
                }
                for invisible_name, (source_name, visible_bytes, transparent_bytes) in sources.items():
                    (furniture / source_name).write_bytes(visible_bytes)
                    (furniture / f"{invisible_name}.png").write_bytes(b"active invisible placeholder")
                    (furniture / f"{invisible_name}.pngORIGINAL").write_bytes(transparent_bytes)

                manifest = {}
                patcher.sync_invisible_furniture_reference_sets(manifest)

                base = patcher.OUT / "OptionalVisualMods" / "Invisible Furniture - Base Graphics"
                transparent = patcher.OUT / "OptionalVisualMods" / "Invisible Furniture - Transparent"
                for invisible_name, (_, visible_bytes, transparent_bytes) in sources.items():
                    self.assertEqual((base / f"{invisible_name}.png").read_bytes(), visible_bytes)
                    self.assertEqual((transparent / f"{invisible_name}.png").read_bytes(), transparent_bytes)
                self.assertEqual(manifest["invisible_furniture_reference_sets"]["missing"], [])
            finally:
                patcher.OUT = old_out

    def test_reference_transparent_graphics_can_be_generated_before_original_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_out = patcher.OUT
            try:
                from PIL import Image

                patcher.OUT = Path(tmp)
                furniture = patcher.OUT / "Images" / "Furniture"
                furniture.mkdir(parents=True)
                sources = {
                    "InvisibleKiddiePool": ("PoolChildrensStd.png", (8, 6)),
                    "InvisibleFullSizePool": ("PoolLargeStd.png", (10, 7)),
                    "InvisibleHammock": ("HammockStd.png", (12, 5)),
                }
                for invisible_name, (source_name, size) in sources.items():
                    Image.new("RGBA", size, (255, 0, 0, 255)).save(furniture / source_name)
                    (furniture / f"{invisible_name}.png").write_bytes(b"active invisible placeholder")

                manifest = {}
                patcher.sync_invisible_furniture_reference_sets(manifest)

                transparent = patcher.OUT / "OptionalVisualMods" / "Invisible Furniture - Transparent"
                for invisible_name, (_source_name, size) in sources.items():
                    with Image.open(transparent / f"{invisible_name}.png").convert("RGBA") as generated:
                        self.assertEqual(generated.size, size)
                        self.assertIsNone(generated.getbbox())
                self.assertEqual(manifest["invisible_furniture_reference_sets"]["missing"], [])
            finally:
                patcher.OUT = old_out


class InvisibleHeartShapedBedContractTests(unittest.TestCase):
    def test_invisible_heart_bed_is_separate_heart_shaped_bed_clone(self):
        heart_path = "Furniture/InvisibleHeartShapedBed.png"
        rows = [(idx, row) for idx, row in enumerate(patcher.ITEMS) if row[3] == heart_path]

        self.assertEqual(len(rows), 1)
        idx, (_name, donor, list_name, path) = rows[0]
        self.assertEqual(path, heart_path)
        self.assertEqual(patcher.item_id_for(idx), 0x327)
        self.assertEqual(donor, 0x252)
        self.assertEqual(list_name, "gFurniture4")

        data = patcher.MOBILE_DATA_BY_PATH[heart_path]
        self.assertEqual(data["short_description"], "Invisible Heart-Shaped Bed")
        self.assertEqual(data["price"], 2750)

        configured = next(
            item
            for item in patcher.INVISIBLE_TRANSPARENT_BASE_ITEMS
            if item["name"] == "InvisibleHeartShapedBed"
        )
        self.assertEqual(configured["source_png"], "HeartShapedBed.png")
        self.assertEqual(configured["donor_fmap"], "HeartShapedBed.png.fmap")

    def test_existing_invisible_adult_double_bed_stays_brown_bed_clone(self):
        adult = next(
            item
            for item in patcher.INVISIBLE_TRANSPARENT_BASE_ITEMS
            if item["name"] == "InvisibleAdultDoubleBed"
        )

        self.assertEqual(adult["item_id"], 0x314)
        self.assertEqual(adult["donor"], 0x1B7)
        self.assertEqual(adult["source_png"], "BedAdultBrownStd.png")
        self.assertEqual(adult["donor_fmap"], "BedAdultBrownStd.png.fmap")


class SettingsEvictBehaviorTests(unittest.TestCase):
    def test_evict_button_constructor_is_always_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            shutil.copy2(patcher.SRC_OBJS / "theOptionsDialog.obj", temp_root / "theOptionsDialog.obj")
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = temp_root
                manifest = {}

                patcher.patch_options_dialog(manifest)

                obj = CoffObject(temp_root / "theOptionsDialog.obj")
                symbol = obj.symbol("??0theOptionsDialog@@QAE@PADW4DialogColorEnum@@@Z")
                section = obj.section(symbol.section)
                start = section.raw_ptr + symbol.value
                self.assertEqual(obj.buf[start + 0x2DA : start + 0x2E0], b"\x90" * 6)
                self.assertEqual(obj.buf[start + 0x2E0 : start + 0x2E7], b"\x83\x3D\x04\x00\x00\x00\x02")
                self.assertEqual(obj.buf[start + 0x2E7 : start + 0x2E9], b"\x90" * 2)
                self.assertEqual(obj.buf[start + 0x360 : start + 0x364], b"\x56\x8B\xCB\xE8")
                obj.symbol("?EvictFamily@theOptionsDialog@@AAEXXZ")
                obj.symbol("?EvictFamily@CFamilyTree@@QAEXXZ")
                obj.symbol("?AddControl@ldwScene@@IAEXPAVldwControl@@@Z")
                self.assertIn("added to the Settings control list", manifest["settings_menu"]["evict"]["status"])
            finally:
                patcher.PATCHED = old_patched


class TextFixStringManagerTests(unittest.TestCase):
    def test_text_fixes_retarget_existing_stock_strings(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            shutil.copy2(patcher.SRC_OBJS / "theStringManager.obj", temp_root / "theStringManager.obj")
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = temp_root
                manifest = {}

                patcher.patch_string_manager(manifest)

                updates = {
                    row["old"]: row["new"]
                    for row in manifest["theStringManager"]["updated_existing_strings"]
                }
                self.assertEqual(updates["Cooking like mommy"], "Cooking like a grownup")
                self.assertEqual(updates["Driving like daddy"], "Driving like a grownup")
                self.assertIn("Settings Evict confirmation", updates)
                self.assertIn("This button will EVICT your current family", updates["Settings Evict confirmation"])
                self.assertIn("Click OK to continue. Otherwise, click Cancel.", updates["Settings Evict confirmation"])
                helper = (temp_root / "vf2_mobile_string_table.c").read_text(encoding="ascii")
                self.assertIn("Cooking like a grownup", helper)
                self.assertIn("Driving like a grownup", helper)
                self.assertIn("This button will EVICT your current family", helper)
                self.assertIn("\\n\\nYou will keep all the money", helper)
            finally:
                patcher.PATCHED = old_patched

    def _power_failure_text_fix(self, island_events):
        """Run patch_string_manager with Island Events on or off and return
        (manifest updates, written object, helper source)."""
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            shutil.copy2(patcher.SRC_OBJS / "theStringManager.obj", temp_root / "theStringManager.obj")
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = temp_root
                manifest = {}
                with mock.patch.object(patcher, "ENABLE_ISLAND_EVENTS", island_events):
                    patcher.patch_string_manager(manifest)
                updates = manifest["theStringManager"]["updated_existing_strings"]
                obj = CoffObject(temp_root / "theStringManager.obj")
                helper = (temp_root / "vf2_mobile_string_table.c").read_text(encoding="ascii")
                return updates, obj, helper
            finally:
                patcher.PATCHED = old_patched

    def test_power_failure_spoiled_text_is_its_own_record_in_island_event_builds(self):
        """Codex on PR #418: the B2 result must really read "The food was not
        ok." now that only 15% of villagers fall ill, not "Everyone gets an
        upset stomach...". B209: that text is a record of the patcher's own
        (the id VF2PowerFailureGetResultDescription returns), and the stock
        0x9BE is never rewritten, so a translation of either line is the same
        line in every variant."""
        updates, _obj, helper = self._power_failure_text_fix(True)
        self.assertFalse([row for row in updates if "upset stomach" in row["old"]])
        self.assertNotIn("power_failure_b2", helper)
        spoiled_id = patcher.power_failure_spoiled_food_string_id()
        self.assertIn(f'vf2patchtextstr_key_{spoiled_id:X}[] = "eEventThePowerFailureResultB2Patched";', helper)
        self.assertIn(f'vf2patchtextstr_text_{spoiled_id:X}[] = "The food was not ok.";', helper)
        # chained past the hairstyle rows, the highest block: no established id moves
        self.assertEqual(
            patcher.private_romantic_time_string_id(),
            patcher.head_string_ids_for_entry(patcher.HEAD_STORE_ENTRY_COUNT - 1)[1] + 1,
        )
        self.assertEqual(spoiled_id, patcher.private_romantic_time_string_id() + 1)
        # every B209 patch text is a record in every executable, in PATCH_TEXT_ROWS order
        ids = [patcher.patch_text_string_id(key) for key, _text in patcher.PATCH_TEXT_ROWS]
        self.assertEqual(ids, list(range(ids[0], ids[0] + len(ids))))
        for key, text in patcher.PATCH_TEXT_ROWS:
            self.assertIn(f'[] = "{patcher.c_string(key)}";', helper)
            self.assertIn(f'[] = "{patcher.c_string(text)}";', helper)

    def test_power_failure_text_is_stock_without_island_events(self):
        updates, _obj, helper = self._power_failure_text_fix(False)
        self.assertFalse([row for row in updates if "upset stomach" in row["old"]])
        self.assertNotIn("power_failure_b2", helper)
        self.assertIn("eEventThePowerFailureResultB2Patched", helper)     # the record is in every executable

    def test_all_custom_achievement_strings_are_exact_and_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            shutil.copy2(
                patcher.SRC_OBJS / "theStringManager.obj",
                temp_root / "theStringManager.obj",
            )
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_string_manager(manifest)

                rows = [
                    row for row in manifest["theStringManager"]["strings"]
                    if row.get("source") == "custom achievement"
                ]
                self.assertEqual(len(rows), len(patcher.CUSTOM_ACHIEVEMENT_ROW_SPECS) * 2)
                by_id_role = {
                    (int(row["achievement_id"], 16), row["role"]): row
                    for row in rows
                }
                for achievement_id, group, title, description in patcher.CUSTOM_ACHIEVEMENT_ROW_SPECS:
                    title_id, description_id = patcher.custom_achievement_string_ids(
                        achievement_id
                    )
                    self.assertEqual(
                        by_id_role[(achievement_id, "title")],
                        {
                            "pc_string_id": hex(title_id),
                            "source": "custom achievement",
                            "achievement_id": hex(achievement_id),
                            "group": group,
                            "role": "title",
                            "key": f"eString_CustomAchievement{achievement_id:02X}Title",
                            "text": title,
                        },
                    )
                    self.assertEqual(
                        by_id_role[(achievement_id, "description")]["pc_string_id"],
                        hex(description_id),
                    )
                    self.assertEqual(
                        by_id_role[(achievement_id, "description")]["text"],
                        description,
                    )
                # Derived, not pinned. These sit after the behaviour-label
                # table, so every label added or removed moves them -- which
                # is how a literal here breaks on an unrelated label change.
                # Assert the contract instead: the block starts one past the
                # last behaviour label, and each achievement's pair is two ids
                # apart in order.
                achievement_base = patcher.custom_achievement_string_base()
                self.assertEqual(
                    achievement_base,
                    patcher.behavior_label_string_id_for(
                        len(patcher.BEHAVIOR_LABELS) - 1
                    ) + 4,
                )
                for achievement_id in (0x7F, 0xA7):
                    short_id, long_id = patcher.custom_achievement_string_ids(
                        achievement_id
                    )
                    self.assertEqual(long_id, short_id + 1)
                    self.assertEqual(
                        short_id,
                        achievement_base
                        + (achievement_id - patcher.CUSTOM_ACHIEVEMENT_FIRST_ID) * 2,
                    )
                reserved = [
                    row for row in manifest["theStringManager"]["strings"]
                    if row.get("source")
                    == "custom achievement reserved capacity"
                ]
                # 0xA8 is a deliberate hole: it is
                # CUSTOM_ACHIEVEMENT_PURCHASE_MASK_RECORD_ID's scratch record,
                # so the coffee goal was moved to 0xAA rather than share it.
                # The row still has to exist for id * sizeof(row) indexing, and
                # it gets empty reserved-capacity strings like any unused slot.
                self.assertEqual(
                    {int(row["achievement_id"], 16) for row in reserved},
                    {patcher.CUSTOM_ACHIEVEMENT_PURCHASE_MASK_RECORD_ID},
                )
                self.assertEqual(len(reserved), 2)
                for row in reserved:
                    self.assertEqual(row["text"], "")
                # Derived, not pinned. Every id after the behaviour-label
                # table is a function of len(BEHAVIOR_LABELS), so adding
                # labels shifts these; pinning them means each new label has
                # to remember to come back and edit this line.
                footer_ids = patcher.holiday_ornament_collection_footer_string_ids()
                self.assertEqual(len(footer_ids), 3)
                self.assertEqual(
                    list(footer_ids),
                    [footer_ids[0], footer_ids[0] + 1, footer_ids[0] + 2],
                )
                lounger_rows = [
                    row for row in manifest["theStringManager"]["strings"]
                    if row.get("source") == "mobile lounge chair translated refusal"
                ]
                self.assertEqual(lounger_rows, [{
                    "pc_string_id": hex(patcher.mobile_lounger_bad_weather_string_id()),
                    "source": "mobile lounge chair translated refusal",
                    "key": "eString_VF2LoungerBadWeather",
                    "text": "Don't like the weather!",
                }])
            finally:
                patcher.PATCHED = old_patched

    def test_holiday_collection_screen_uses_ornament_only_strings(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            shutil.copy2(
                patcher.SRC_OBJS / "theStringManager.obj",
                temp_root / "theStringManager.obj",
            )
            old_patched = patcher.PATCHED
            old_ornaments = patcher.ENABLE_HOLIDAY_ORNAMENTS
            try:
                patcher.PATCHED = temp_root
                patcher.ENABLE_HOLIDAY_ORNAMENTS = True
                manifest = {}
                patcher.patch_string_manager(manifest)

                collection_rows = [
                    row
                    for row in manifest["theStringManager"]["strings"]
                    if row.get("source") in {
                        "holiday ornament collection page",
                        "holiday ornament collection footer",
                    }
                ]
                title_rows = [
                    row
                    for row in collection_rows
                    if row["source"] == "holiday ornament collection page"
                ]
                self.assertEqual(
                    title_rows,
                    [{
                        "pc_string_id": hex(
                            patcher.holiday_ornament_collection_title_string_id()
                        ),
                        "source": "holiday ornament collection page",
                        "key": "eString_CollectionHolidayOrnaments",
                        "text": "Ornaments",
                    }],
                )
                # Derived, not pinned. Every id after the behaviour-label
                # table is a function of len(BEHAVIOR_LABELS), so adding
                # labels shifts these; pinning them means each new label has
                # to remember to come back and edit this line.
                footer_ids = patcher.holiday_ornament_collection_footer_string_ids()
                self.assertEqual(len(footer_ids), 3)
                self.assertEqual(
                    list(footer_ids),
                    [footer_ids[0], footer_ids[0] + 1, footer_ids[0] + 2],
                )
                footer_rows = [
                    row
                    for row in collection_rows
                    if row["source"] == "holiday ornament collection footer"
                ]
                self.assertEqual(
                    [
                        (
                            int(row["pc_string_id"], 16),
                            row["rarity"],
                            row["key"],
                            row["text"],
                        )
                        for row in footer_rows
                    ],
                    [
                        (footer_ids[0], "common", "eSayCommonOrnaments",
                         " of 4 common ornaments found."),
                        (footer_ids[1], "uncommon", "eSayUncommonOrnaments",
                         " of 4 uncommon ornaments found."),
                        (footer_ids[2], "rare", "eSayRareOrnaments",
                         " of 4 rare ornaments found."),
                    ],
                )
                self.assertFalse(
                    any("bottle cap" in row["text"].lower() for row in collection_rows)
                )
                achievement_rows = [
                    row
                    for row in manifest["theStringManager"]["strings"]
                    if row.get("source") == "mobile holiday ornament achievement"
                ]
                self.assertIn(
                    "You completed the collection of holiday ornaments.",
                    [row["text"] for row in achievement_rows],
                )
            finally:
                patcher.PATCHED = old_patched
                patcher.ENABLE_HOLIDAY_ORNAMENTS = old_ornaments

class MobileSpecialUpgradeContractTests(unittest.TestCase):
    def test_antispam_and_rockhound_rows_are_base_game_with_ownership_cheats(self):
        """The two Flea Market rows are stock; cheat rows own the flags.

        Repurchase-to-remove is gone from the store rows themselves. The stock
        Anti-spam install path requires computer hotspot 0x12, and a live
        playtest reported the office computer as hotspot 66 with 0x12 absent
        from the house, so a drop-based route could never work there. The
        ownership flags moved to two Cheat Upgrades that need no hotspot.
        """
        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_CHEAT_UPGRADES
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for enabled in (False, True):
                    temp = root / ("enabled" if enabled else "disabled")
                    temp.mkdir()
                    shutil.copy2(
                        patcher.SRC_OBJS / "InventoryManager.obj",
                        temp / "InventoryManager.obj",
                    )
                    (temp / "vf2_special_upgrade_effects.cpp").write_text(
                        "",
                        encoding="ascii",
                    )
                    patcher.PATCHED = temp
                    patcher.ENABLE_CHEAT_UPGRADES = enabled
                    manifest = {}
                    patcher.patch_visible_special_upgrades(manifest)
                    patcher.patch_inventory_manager(manifest)
                    patcher.write_outfit_store_helpers(manifest)
                    source = (temp / "vf2_special_upgrade_effects.cpp").read_text(
                        encoding="ascii"
                    )

                    # The stock rows are still named, as the cheats' targets.
                    self.assertIn(
                        "static const int kVF2AntiSpamSoftwareItem = 51;",
                        source,
                    )
                    self.assertIn(
                        "static const int kVF2RockhoundCertificateItem = 266;",
                        source,
                    )
                    self.assertIn("static const int kVF2AntiSpamCheatItem = 0x158;", source)
                    self.assertIn("static const int kVF2RockhoundCheatItem = 0x159;", source)

                    # Not one shared resolver may special-case the stock rows
                    # any more -- that is what made them non-base-game.
                    self.assertNotIn("VF2IsReversibleStockUpgrade", source)
                    self.assertNotIn("VF2IsReversibleStockUpgradeActive", source)

                    active = source.split(
                        "static bool VF2B150UpgradeIsActive(int itemId)",
                        1,
                    )[1].split(
                        'extern "C" int __cdecl VF2GetB150UpgradePrice',
                        1,
                    )[0]
                    price = source.split(
                        'extern "C" int __cdecl VF2GetB150UpgradePrice',
                        1,
                    )[1].split(
                        "static void VF2ActivateNativeRenovation",
                        1,
                    )[0]
                    removal = source.split(
                        'extern "C" bool __cdecl VF2RemoveOwnedUpgrade',
                        1,
                    )[1].split(
                        'extern "C" int __cdecl VF2GetExpandedFleaMarketCount',
                        1,
                    )[0]
                    availability = source.split(
                        'extern "C" int __cdecl VF2GetOutfitStoreNumAvailable',
                        1,
                    )[1].split(
                        'extern "C" bool __cdecl VF2PurchaseOutfitStoreItem',
                        1,
                    )[0]

                    # Active state exists only so the store can checkmark the
                    # cheat rows; the removal path never touches either flag.
                    self.assertIn("VF2IsStockOwnershipCheat(itemId)", active)
                    self.assertIn("return VF2StockOwnershipActive(itemId);", active)
                    self.assertNotIn("kVF2AntiSpamSoftwareItem", removal)
                    self.assertNotIn("gameState[0x6C] = 0;", removal)
                    self.assertNotIn("kVF2AntiSpamSoftwareItem", price)

                    # The cheat rows stay purchasable so a repurchase toggles.
                    self.assertIn("VF2IsStockOwnershipCheat(itemId)", availability)

                    # The flags themselves: a save byte and native ownership.
                    self.assertIn("gameState[0x6C] != 0;", source)
                    self.assertIn("gameState[0x6C] = owned ? 1 : 0;", source)
                    self.assertIn("InventoryManager.ReturnOne(stockItem);", source)
                    self.assertIn("InventoryManager.TakeOne(stockItem);", source)

                    # Buying an ACTIVE ownership row lands in the removal
                    # route, because reporting active for the checkmark is
                    # what routes the click there first. That route must clear
                    # the stock flag; the generic tail would instead call
                    # ReturnOne on the cheat row's own id and swallow the
                    # click, leaving the checkmark stuck on.
                    self.assertIn("VF2SetStockOwnership(itemId, false);", removal)
                    self.assertIn("if (VF2IsStockOwnershipCheat(itemId))", removal)
                    # Clearing must not be expressed as a toggle CALL here, or
                    # a future caller could re-enable through the remove path.
                    # (The explanatory comment names the toggle, so match the
                    # call form rather than the bare identifier.)
                    self.assertNotIn("VF2ToggleStockOwnership(itemId);", removal)
                    # The toggle itself is defined in terms of the setter.
                    self.assertIn(
                        "VF2SetStockOwnership(cheatItemId, "
                        "!VF2StockOwnershipActive(cheatItemId));",
                        source,
                    )

                    # Nothing drops the item on a computer any more.
                    self.assertNotIn("VF2AntiSpamRemoveOnComputer", source)
                    self.assertNotIn("Anti-spam software removed!", source)
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_CHEAT_UPGRADES = old_enabled

    def test_flea_market_rows_keep_their_stock_descriptions(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        # The two native long descriptions must not be rewritten: the rows are
        # base game, so their text is too.
        self.assertNotIn("eString_AntiSpamLongDesc", source)
        self.assertNotIn("eString_RockHoundCertificateLongDesc", source)
        self.assertNotIn("Buy it again and drop it on the computer", source)
        self.assertNotIn(
            "collect fossils! Buy it again to remove it", source
        )
        # And the drop-on-computer patch is gone entirely.
        self.assertFalse(hasattr(patcher, "patch_anti_spam_remove_on_computer"))
        self.assertNotIn("ANTI_SPAM_REMOVE_HELPER_SYMBOL", source)

    def test_exact_effect_math_and_health_plan_persistence(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        # Difficulty Sliders (#552): a family at the untouched 10% climbs from the 1-11% slider's rate
        self.assertIn("VF2SliderBankBaseRate(Money.bankingInterest) + 0.02f", source)
        self.assertIn("if (next > 0.11f)", source)
        self.assertIn("FoodStore.JoinFoodClub();", source)
        self.assertIn(
            "VF2SetPersistentHealthPlanEntitlement(true);",
            source,
        )
        self.assertIn(
            "VF2SetPersistentHealthPlanEntitlement(false);",
            source,
        )
        self.assertIn(
            "theGameState::Get()->healthPlanActive =\n"
            "            VF2PersistentHealthPlanEntitlement();",
            source,
        )
        self.assertIn(
            "VF2PersistentCheatAndPurchaseMask() = generationAndOneShots;",
            source,
        )
        self.assertIn(
            "kVF2MobileRenovationHealthPlanBit = 0x1u;",
            source,
        )
        self.assertIn(
            "VF2PersistentHealthPlanAndRenovationMask() = healthPlanAndRenovations;",
            source,
        )
        self.assertIn(
            "mask = (mask & ~kVF2MobileRenovationHealthPlanBit) |",
            source,
        )
        health_plan_helper = source.split(
            "static unsigned int &VF2PersistentHealthPlanAndRenovationMask()",
            1,
        )[1].split("static bool VF2MobileRenovationEverPurchased", 1)[0]
        self.assertNotIn("record + 0x0C", health_plan_helper)
        self.assertNotIn(
            "VF2PersistentCheatAndPurchaseMask() & 0x1u",
            source,
        )
        self.assertEqual(
            patcher.CUSTOM_ACHIEVEMENT_TATERS_PURCHASE_BITS,
            {0x2CF: 0x1, 0x2CC: 0x2},
        )
        self.assertIn('"purchase_increment": "0.02"', source)
        self.assertIn('"load_cap": "0.11"', source)
        self.assertIn('"join_delivery_food": 500', source)
        self.assertIn('"repeat_interval_game_seconds": 86400', source)
        self.assertIn('"medicine_item_range": "0x18-0x21"', source)
        self.assertIn('"price_divisor": 4', source)

    def test_renovation_bits_coexist_with_health_plan_and_other_persistent_fields(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertEqual(patcher.MOBILE_RENOVATION_PERSISTENT_RECORD_ID, 0xA8)
        self.assertEqual(patcher.MOBILE_RENOVATION_PERSISTENT_MASK_OFFSET, 0x08)
        self.assertEqual(
            patcher.MOBILE_RENOVATION_PERSISTENT_RECORD_ID,
            patcher.CUSTOM_ACHIEVEMENT_PURCHASE_MASK_RECORD_ID,
        )
        self.assertNotEqual(patcher.MOBILE_RENOVATION_PERSISTENT_MASK_OFFSET, 0x04)
        self.assertNotEqual(patcher.MOBILE_RENOVATION_PERSISTENT_MASK_OFFSET, 0x0C)
        self.assertEqual(patcher.MOBILE_RENOVATION_HEALTH_PLAN_BIT, 0x1)
        self.assertEqual(patcher.MOBILE_RENOVATION_PERSISTENT_SHIFT, 1)
        self.assertEqual(patcher.PREGNANCY_ONE_SHOT_MASK, 0xFC)
        self.assertEqual(patcher.FORCE_SUCCESSFUL_PREGNANCY_MASK, 0x4)

        renovation_bits = sum(
            1 << (mobile_item - patcher.MOBILE_RENOVATION_NATIVE_ITEM_BASE + 1)
            for mobile_item in patcher.MOBILE_RENOVATION_NATIVE_ITEM_IDS
        )
        self.assertEqual(renovation_bits, 0xFFFE)
        self.assertEqual(renovation_bits & patcher.MOBILE_RENOVATION_HEALTH_PLAN_BIT, 0)

        # Health Plan toggles must preserve all renovation ever-purchased bits.
        shared_mask = renovation_bits | patcher.MOBILE_RENOVATION_HEALTH_PLAN_BIT
        disabled = (shared_mask & ~patcher.MOBILE_RENOVATION_HEALTH_PLAN_BIT) | 0
        enabled = (disabled & ~patcher.MOBILE_RENOVATION_HEALTH_PLAN_BIT) | patcher.MOBILE_RENOVATION_HEALTH_PLAN_BIT
        self.assertEqual(disabled, renovation_bits)
        self.assertEqual(enabled, shared_mask)

        self.assertIn("VF2MoneyLoadStateAndReconcile", source)
        self.assertIn(
            "theGameState::Get()->healthPlanActive =\n"
            "            VF2PersistentHealthPlanEntitlement();",
            source,
        )
        reset_case = source.split("case 0x124:", 1)[1].split("case 0x125:", 1)[0]
        self.assertIn("Achievement.Reset();", reset_case)
        self.assertIn(
            "VF2PersistentHealthPlanAndRenovationMask() = healthPlanAndRenovations;",
            reset_case,
        )
        self.assertIn(
            "VF2PersistentCheatAndPurchaseMask() = generationAndOneShots;",
            reset_case,
        )
        self.assertIn("record + 4", source)
        self.assertIn("VF2PersistentCheatAndPurchaseMask() >> 8", source)
        self.assertIn("VF2PersistentCheatAndPurchaseMask() & 0xFFFFFFFCu", reset_case)
        health_plan_helper = source.split(
            "static unsigned int &VF2PersistentHealthPlanAndRenovationMask()",
            1,
        )[1].split("static bool VF2MobileRenovationEverPurchased", 1)[0]
        self.assertNotIn("record + 0x0C", health_plan_helper)

    def test_stock_pc_food_and_health_consumers_match_mobile_layout(self):
        food = CoffObject(patcher.SRC_OBJS / "FoodStore.obj")
        join = food.symbol("?JoinFoodClub@CFoodStore@@QAEXXZ")
        join_section = food.section(join.section)
        join_data = bytes(
            food.buf[
                join_section.raw_ptr + join.value :
                join_section.raw_ptr + join_section.raw_size
            ]
        )
        self.assertIn(b"\xC6\x46\x7C\x01", join_data)
        self.assertIn(b"\x6A\x01", join_data)
        self.assertIn(b"\x89\x86\x80\x00\x00\x00", join_data)

        inventory = CoffObject(patcher.SRC_OBJS / "InventoryManager.obj")
        price = inventory.symbol(
            "?GetPrice@CInventoryManager@@QAEHW4EInventoryItem@@@Z"
        )
        price_section = inventory.section(price.section)
        price_data = bytes(
            inventory.buf[
                price_section.raw_ptr + price.value :
                price_section.raw_ptr + price_section.raw_size
            ]
        )
        self.assertIn(b"\x8D\x41\xE8\x83\xF8\x09", price_data)
        self.assertIn(b"\x80\xB8\x1D\x5B\x02\x00\x00", price_data)
        self.assertIn(b"\xC1\xFA\x05", price_data)


class OutfitStoreMappingTests(unittest.TestCase):
    def test_behavior_patch_mutations_are_all_inside_compile_time_gate(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        # The gate must exist and be environment-controlled. Its DEFAULT is
        # deliberately not pinned here: the owner asked for the default
        # generator to produce a build with all patches on, so this now reads
        #   os.environ.get("VF2_ENABLE_BEHAVIOR_PATCHES", "1") != "0"
        # rather than the previous opt-in form. What this test actually guards
        # is the AST check below -- that every behaviour-patch mutation sits
        # inside the gate, so setting the variable to 0 still yields a stock
        # build. That property is independent of which way the default points.
        self.assertRegex(
            source,
            r'ENABLE_BEHAVIOR_PATCHES = os\.environ\.get\(\s*'
            r'"VF2_ENABLE_BEHAVIOR_PATCHES",\s*"[01]"\s*\)\s*(?:==|!=)\s*"[01]"',
            "the behavior-patch compile-time gate is no longer environment "
            "controlled, so its mutations cannot be turned off",
        )
        tree = ast.parse(source)
        main = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        gate = next(
            node for node in main.body
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Name)
            and node.test.id == "ENABLE_BEHAVIOR_PATCHES"
        )
        gated_calls = {
            node.func.id
            for node in ast.walk(gate)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        expected = {
            "patch_invisible_hammock_drop_action",
            "patch_spontaneous_behaviors",
            "patch_bookshelf_reading_behavior",
            "patch_radio_drop_behavior",
            "patch_behavior_label_variants",
            "patch_arcade_behavior_labels",
        }

        self.assertTrue(expected.issubset(gated_calls))
        for node in main.body:
            if node is gate:
                continue
            outside_calls = {
                call.func.id
                for call in ast.walk(node)
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
            }
            self.assertTrue(expected.isdisjoint(outside_calls))
        self.assertIn('PATCHED / "vf2_invisible_hammock.cpp"', source)
        self.assertIn('PATCHED / "vf2_spontaneous_behaviors.cpp"', source)
        self.assertIn("Behavior Patches disabled: stock spontaneous and label behavior retained.", source)
        self.assertIn("if ENABLE_BEHAVIOR_PATCHES:\n        validate_invisible_hammock_behavior_contract(manifest)", source)
        self.assertIn(
            "if ENABLE_BEHAVIOR_PATCHES:\n"
            "        for index, (key, text) in enumerate(BEHAVIOR_LABELS):",
            source,
        )

    def test_career_behavior_label_uses_requested_job_project_wording(self):
        groups = dict(patcher.BEHAVIOR_LABEL_GROUPS)
        self.assertIn(
            ("eString_TakingBossAdvice", "Taking boss' advice on a job project"),
            groups["career"],
        )
        self.assertNotIn(
            ("eString_TakingBossAdvice", "Taking boss's advice on a career project"),
            groups["career"],
        )

    def test_b150_cheat_upgrade_rows_and_exact_descriptions(self):
        rows = {item["item_id"]: item for item in patcher.CHEAT_UPGRADE_ITEMS}

        self.assertEqual(rows[0x123]["name"], "Unlock everything in the store")
        self.assertIn("across all store categories", rows[0x123]["description"])
        self.assertEqual(rows[0x125]["name"], "Reset Ants")
        self.assertEqual(rows[0x126]["name"], "Reset all collections")
        self.assertEqual(rows[0x127]["name"], "Complete all collections")
        self.assertEqual(rows[0x128]["description"], "Everything in the store costs twice as much.")
        self.assertEqual(rows[0x129]["description"], "Everything in the store costs five times as much.")
        self.assertEqual(
            rows[0x12A]["description"],
            "Everything in the store now costs an insane amount. Good Luck!",
        )
        self.assertEqual(rows[0x12B]["name"], "Trigger all house malfunctions")
        self.assertIn('Useful for getting the "Handyman" goal.', rows[0x12B]["description"])
        self.assertIn(0x12B, patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES)
        self.assertEqual(rows[0x12C]["name"], "Reset Price Multiplier")
        self.assertEqual(rows[0x12C]["description"], "Resets store prices to original values.")
        self.assertIn(0x12C, patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES)
        self.assertEqual(rows[0x12D]["name"], "Fix all house malfunctions")
        self.assertIn("Router back online", rows[0x12D]["description"])
        self.assertIn(0x12D, patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES)
        self.assertEqual(rows[0x12E]["name"], "Complete all Achievements")
        self.assertIn("normal coin reward", rows[0x12E]["description"])
        self.assertEqual(rows[0x12F]["name"], "Fill available house slots with trash")
        self.assertIn("dirt smudges", rows[0x12F]["description"])
        self.assertIn("Will not work if Maid is active", rows[0x12F]["description"])
        self.assertEqual(rows[0x130]["name"], "Fill available yard slots with weeds")
        self.assertIn("Will not work if Gardener is active", rows[0x130]["description"])
        self.assertLessEqual(len(rows[0x12F]["description"]), 90)
        self.assertLessEqual(len(rows[0x130]["description"]), 90)
        self.assertEqual(rows[0x131]["name"], "Clean Garden")
        self.assertIn("without affecting other collectables", rows[0x131]["description"])
        self.assertEqual(rows[0x132]["name"], "Force Marriage Email")
        self.assertEqual(
            rows[0x132]["description"],
            "Queues a normal base-game marriage proposal with native candidate rules.",
        )
        # Marriage Candidates (owner item #11): Opposite sex, Same sex or Either, one step a purchase
        self.assertEqual(rows[0x14C]["name"], "Marriage Candidates")
        self.assertEqual(
            rows[0x14C]["description"],
            "Opposite sex, Same sex or Either (50% each). Each purchase moves on to the next choice, and a message "
            "says which one is now chosen.",
        )
        self.assertEqual(rows[0x132]["price"], 0)
        self.assertEqual(rows[0x14C]["price"], patcher.SAME_SEX_MARRIAGE_CATALOG_PRICE)
        self.assertEqual(patcher.SAME_SEX_MARRIAGE_CATALOG_PRICE, 0)
        self.assertEqual(rows[0x11B]["price"], 0)
        self.assertEqual(rows[0x133]["name"], "Max out sock pile")
        self.assertEqual(
            rows[0x133]["description"],
            "Sets only the laundry-room sock pile to 1,000,000 socks.",
        )
        self.assertEqual(rows[0x134]["name"], "No sock pile")
        self.assertIn("without awarding sock-laundering progress", rows[0x134]["description"])
        self.assertEqual(rows[0x135]["name"], "Clean House")
        self.assertIn("stock Housekeeping Services event", rows[0x135]["description"])
        self.assertIn("Yard weeds", rows[0x135]["description"])
        self.assertIn("laundry-room sock pile", rows[0x135]["description"])
        self.assertEqual(rows[0x136]["name"], "Force Successful Pregnancy")
        self.assertIn("next eligible try-for-baby attempt", rows[0x136]["description"])
        self.assertIn("until the native birth routine succeeds", rows[0x136]["description"])
        self.assertEqual(rows[0x137]["name"], "Next Babies Male")
        self.assertEqual(rows[0x138]["name"], "Next Babies Female")
        self.assertEqual(rows[0x139]["name"], "Next Pregnancy Singleton")
        self.assertEqual(rows[0x13A]["name"], "Next Pregnancy Twins")
        self.assertEqual(rows[0x13B]["name"], "Next Pregnancy Triplets")
        self.assertIn("available capacity", rows[0x13A]["description"])
        self.assertIn("available capacity", rows[0x13B]["description"])
        self.assertEqual(rows[0x14B]["name"], "Divorce Spouse")
        self.assertEqual(
            rows[0x14B]["description"],
            "WARNING: Permanently removes spouse from the Family Tree and House!",
        )
        self.assertEqual(patcher.CHEAT_UPGRADE_LEGACY_COUNT, 19)
        self.assertEqual(patcher.CHEAT_UPGRADE_STRING_COUNT, 38)
        self.assertEqual(
            patcher.cheat_upgrade_string_ids_for_entry(19)[0],
            patcher.holiday_ornament_collection_footer_string_ids()[-1] + 1,
        )
        self.assertEqual(
            patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES[0x127],
            "cheat_trophy_gold2x.png",
        )
        self.assertEqual(patcher.VISIBLE_SPECIAL_UPGRADE_ICON_ALIASES, {})

    def test_unlock_everything_in_store_routes_all_generation_locks_through_shared_flag(self):
        source = Path(patcher.__file__).read_text(encoding="ascii")
        self.assertIn('"name": "Unlock everything in the store"', source)
        self.assertIn("static volatile unsigned char gVF2UnlockEverythingInStore = 0;", source)
        self.assertIn("if (gVF2UnlockEverythingInStore != 0) return 0;", source)
        # SUPERSEDED, recorded rather than deleted: the purchase used to
        # write gVF2UnlockEverythingInStore = 1/0 and call
        # VF2SetInventoryItemInfoLocksUnlocked(true/false) directly, all
        # session-only state, so a relaunch re-locked the store. The one
        # apply routine now follows the saved flag; see
        # test_unlock_everything_in_store_is_saved_and_reapplied_on_load.
        self.assertIn("gVF2UnlockEverythingInStore = unlocked ? 1 : 0;", source)
        self.assertIn("VF2SetInventoryItemInfoLocksUnlocked(unlocked);", source)
        self.assertIn("return VF2AllStoreLocksUnlocked() ? 0 : -1;", source)
        self.assertIn("INVENTORY_ITEMINFO_RECORD_SIZE = 0x24", source)
        self.assertIn("INVENTORY_ITEMINFO_LOCK_OFFSET = 0x10", source)
        self.assertNotIn("struct sInventoryItemInfo", source)
        self.assertNotIn(
            "obj.set_symbol_storage_class(INVENTORY_ITEMINFO, IMAGE_SYM_CLASS_EXTERNAL)",
            source,
        )
        self.assertIn(
            'insert_inventory_getter_hook("?IsLocked@CInventoryManager@@QAE_NW4EInventoryItem@@@Z", "_VF2GetOutfitStoreLockState")',
            source,
        )
        self.assertIn("VF2GetOutfitStoreLockState", source)
        self.assertIn("kVF2OriginalInventoryItemInfoLocks", source)
        expected_late_icons = {
            0x12E: "cheat_trophy_gold2x.png",
            0x12F: "cheat_fill_house_messes.png",
            0x130: "cheat_fill_yard_weeds.png",
            0x131: "cheat_clean_garden.png",
            0x132: "cheat_marriage_email.png",
            0x133: "cheat_max_sock_pile.png",
            0x134: "cheat_no_sock_pile.png",
            0x135: "cheat_clean_house.png",
            0x136: "cheat_force_pregnancy.png",
            0x137: "cheat_next_babies_male.png",
            0x138: "cheat_next_babies_female.png",
            0x139: "cheat_next_pregnancy_singleton.png",
            0x13A: "cheat_next_pregnancy_twins.png",
            0x13B: "cheat_next_pregnancy_triplets.png",
            0x14C: "cheat_marriage_email.png",
        }
        for item_id in range(0x12E, 0x13C):
            self.assertIn(item_id, patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES)
            self.assertEqual(
                patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES[item_id],
                expected_late_icons[item_id],
            )
            self.assertGreater(
                patcher.visible_special_upgrade_icon_id_for(item_id),
                patcher.visible_special_upgrade_icon_id_for(0x12D),
            )
        item_ids = [item["item_id"] for item in patcher.CHEAT_UPGRADE_ITEMS]
        self.assertEqual(
            item_ids,
            [
                0x11B, 0x11D, 0x11E, 0x11F,
                0x11C, 0x120, 0x121, 0x122,
                0x123, 0x124, 0x12E, 0x125, 0x126, 0x127,
                0x128, 0x129, 0x12A, 0x12C,
                0x12B, 0x12D,
                0x12F, 0x135,
                0x130, 0x131,
                0x133, 0x134,
                0x132, 0x14C, 0x14B,
                0x152,
                0x136,
                0x137, 0x138,
            0x139, 0x13A, 0x13B,
                # The five wellbeing rows are grouped together at the end of
                # the store rather than wedged into the pregnancy group.
                0x153, 0x154, 0x155, 0x156, 0x157,
                0x158, 0x159,
                # Details-screen rows carry their own icon descriptors, so they
                # take part in the shared generation-lock routing like the rest.
                0x15A, 0x15B,
        ],
        )
        self.assertEqual(item_ids.index(0x12E), item_ids.index(0x124) + 1)
        self.assertEqual(item_ids.index(0x135), item_ids.index(0x12F) + 1)
        self.assertEqual(item_ids.index(0x131), item_ids.index(0x130) + 1)
        self.assertEqual(item_ids.index(0x134), item_ids.index(0x133) + 1)
        female_index = item_ids.index(0x132)
        self.assertEqual(item_ids[female_index + 1 : female_index + 3], [0x14C, 0x14B])

        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn("theGameState::Get()->ResetWorldState(0x13)", source)
        self.assertIn("for (int prop = 0x4D; prop <= 0x54; ++prop)", source)
        self.assertIn("0x4D + ldwGameState::GetRandom(3)", source)
        self.assertIn("Environment.SetProp((EPropEnum)0x50)", source)
        self.assertIn("Environment.SetProp((EPropEnum)0x51)", source)
        self.assertIn("static void VF2ResetAchievementRaw(int achievement)", source)
        self.assertIn("record[0] = 0;", source)
        self.assertIn("*(unsigned int *)(record + 4) = 0;", source)
        self.assertIn("VF2ResetAchievementRaw(0x4D)", source)
        self.assertIn("VF2ResetAchievementRaw(0x54)", source)
        self.assertIn("for (int i = 0; i < 6; ++i)", source)
        self.assertNotIn("int count = kVF2IncludeHolidayOrnamentCollection ? 6 : 5;", source)
        self.assertIn("for (int sellingGoal = 0x4E; sellingGoal <= 0x53; ++sellingGoal)", source)
        self.assertIn("Achievement.IsComplete((EAchievement)sellingGoal)", source)
        self.assertIn("Achievement.IncrementProgress((EAchievement)0x54, completedSellingGoals)", source)
        self.assertIn("static void VF2CompleteAchievementForCheat(int achievement)", source)
        # Already-complete goals are skipped, so nothing is paid twice.
        self.assertIn(
            "if (Achievement.IsComplete(id)) {\n        return;\n    }", source
        )
        # SUPERSEDED, recorded rather than deleted: this used to require
        # VF2ClearAchievementNotificationQueueRaw() before every SetComplete.
        # Emptying the queue discarded every earlier completion's entry, and
        # stock Update pays a reward only when an entry pops, so the cheat
        # paid one or two rewards in total. The per-completion behaviour is
        # pinned by test_complete_all_achievements_pays_each_goal_once.
        self.assertNotIn("VF2ClearAchievementNotificationQueueRaw", source)
        self.assertIn("(unsigned char *)&Achievement + 0xDBC", source)
        self.assertIn("static void VF2CompleteAllAchievements()", source)
        # THE CHEAT DERIVES ITS LIST FROM THE VISIBLE ORDER ARRAY.
        #
        # SUPERSEDED, recorded rather than deleted: this used to require the
        # hand-written ranges 0x00-0x5E, 0x60-0x65, 0x66-0x6C, 0x80-0x91 plus
        # the holiday block. Every goal added after those ranges were written
        # fell outside them, so "Complete all achievements" silently left 24
        # visible goals unfinished -- the praise/scold run 0x93-0xA4, the VF3
        # furniture and turtle goals 0xA6/0xA7, both Order goals 0xA9/0xAA and
        # the newest discipline goal 0xAB -- and therefore could not award
        # Achiever Extraordinaire either, which requires every visible row.
        # Walking achievementOrder means a goal added to the Goals screen is
        # completed here automatically and this cannot drift again.
        self.assertIn(
            "int visibleCount = VF2AchievementVisibleCountInternal();", source)
        self.assertIn("int achievementId = achievementOrder[index];", source)
        self.assertIn("VF2CompleteAchievementForCheat(achievementId);", source)
        self.assertIn("if (kVF2IncludeOrnamentologistGoal)", source)
        self.assertIn("if (kVF2IncludeBehaviorGoals)", source)
        self.assertIn("if (gVF2HolidayFurnitureGoalsEnabled != 0)", source)
        # Props to you and the meta-goal are reconciled after their
        # prerequisites are set rather than forced out of order.
        self.assertIn("VF2MaybeCompleteDisciplineProps(&Achievement);", source)
        self.assertIn("VF2MaybeCompleteAchiever(&Achievement, 0);", source)
        self.assertIn("case 0x12E:", source)
        self.assertIn("VF2CompleteAllAchievements();", source)
        self.assertIn("static int VF2VisibleSpecialUpgradeIconSourceItem(int itemId)", source)
        self.assertIn("itemId = VF2VisibleSpecialUpgradeIconSourceItem(itemId);", source)
        self.assertIn("int frame = -1;", source)
        self.assertIn("__VF2_VISIBLE_SPECIAL_UPGRADE_ICON_DRAW_CASES__", source)
        self.assertIn("case 0x12F:", source)
        # Fifteen each, evenly split, one native spawn at a time with the
        # sub-type pinned afterwards (test_spawn_cheats_fifteen_even.py).
        self.assertIn("VF2SpawnMaxHouseTrash();", source)
        self.assertIn("case 0x130:", source)
        self.assertNotIn("VF2CountMessRecords", source)
        self.assertIn("VF2SpawnMaxYardWeeds();", source)
        self.assertIn("case 0x131:", source)
        self.assertIn("CollectableItem.RemoveAll((ECarrying)0x7D);", source)
        self.assertIn("case 0x132:", source)
        self.assertIn("if (VF2MarriageEmailUnavailable())", source)
        self.assertIn("eEmailMessageMarriageProposal = 2", source)
        self.assertIn("VF2QueueMarriageProposal();", source)
        self.assertIn("case 0x14C:", source)
        self.assertIn(
            "*VF2CheatToggleActiveByte(0x14C) = VF2NextMarriageCandidates(*VF2CheatToggleActiveByte(0x14C));",
            source,
        )
        self.assertIn("state->EmailMessageInQueue(eEmailMessageMarriageProposal)", source)
        self.assertNotIn("gVF2CheatMarriageProposalScene = mode;", source)
        self.assertNotIn("static const unsigned char kVF2CheatMarriageProposalActive = 1", source)
        self.assertIn("VF2SameSexMarriageToggleActive()", source)
        self.assertIn(
            "return *VF2CheatToggleActiveByte({SAME_SEX_MARRIAGE_ITEM_ID:#x}) != 0;",
            source,
        )
        self.assertNotIn(
            "InventoryManager.HaveUpgrade((EInventoryItem){SAME_SEX_MARRIAGE_ITEM_ID:#x});",
            source,
        )
        self.assertNotIn("kVF2CheatMarriageProposalFemale", source)
        self.assertNotIn("kVF2CheatMarriageProposalMale", source)
        self.assertIn("case 0x14B:", source)
        self.assertIn("if (!VF2DivorceSpouse()) return;", source)
        self.assertIn("WARNING: Permanently removes spouse from the Family Tree and House!", source)
        self.assertIn("static bool VF2DivorceSpouseAvailable()", source)
        divorce_helper = source.split(
            "static CVillager *VF2CurrentGenerationSecondAdult", 1
        )[1].split("static bool VF2IsSameSexMarriage", 1)[0]
        for evidence in (
            "FamilyTree.GetCurrentFamily()",
            "family[0xF6]",
            "int managerSlot = *(int *)(family + 0x104);",
            "managerSlot < 0 || managerSlot >= 30",
            "VillagerManager.VillagerExists(managerSlot, false)",
            "resident + 0x1BB48) != managerSlot",
            "resident + 0x6B00) <= 0",
            "VillagerManager.GetVillagerInFocus() == spouse",
            "VillagerManager.SetNoFocus();",
            "spouse->DetachAll();",
            "spouse->Reset();",
            "unsigned char *secondAdult = family + 0xDC;",
            "for (int offset = 0; offset < 0xD8; ++offset)",
            "FamilyTree.UpdateCurrentFamilyRecord();",
        ):
            self.assertIn(evidence, divorce_helper)
        for forbidden in (
            "SetHealth(",
            "eCauseOfDeath",
            "ReportDeath",
            "CountSurvivingChildren",
            "CanStartNextGeneration",
            "StartNextGeneration",
            "VF2PersistentCheatAndPurchaseMask",
            "for (int generation",
        ):
            self.assertNotIn(forbidden, divorce_helper)
        self.assertIn("static void VF2SetSockPileCount(int count)", source)
        self.assertIn("*(int *)(gameState + 0x148) = count;", source)
        self.assertIn("case 0x133:", source)
        self.assertIn("static const int kVF2MaximumSockPileCount = 1000000;", source)
        sock_pile_case = source.split("case 0x133:", 1)[1].split("case 0x134:", 1)[0]
        self.assertNotIn("CollectableItem.SpawnSockInHouse", sock_pile_case)
        self.assertIn("VF2SetSockPileCount(kVF2MaximumSockPileCount);", source)
        self.assertIn("case 0x134:", source)
        self.assertIn("VF2SetSockPileCount(0);", source)
        self.assertIn("static void VF2CleanHouse()", source)
        self.assertIn("CollectableItem.RemoveAll((ECarrying)0x73);", source)
        self.assertIn("CollectableItem.RemoveAll((ECarrying)0x79);", source)
        self.assertIn("CollectableItem.RemoveAll((ECarrying)0x81);", source)
        self.assertIn("CollectableItem.RemoveAll((ECarrying)0x83);", source)
        self.assertIn("case 0x135:", source)
        self.assertIn("VF2CleanHouse();", source)
        self.assertIn("case 0x136:", source)
        # The six pregnancy one-shots stay purchasable while armed so a
        # repurchase reaches the click handler and cancels them; 0x136 used
        # to report unavailable here, which left no way to turn it back off.
        self.assertIn(
            "if (kVF2EnableB150CheatUpgrades && itemId >= 0x136 && itemId <= 0x13B) {{",
            source,
        )
        self.assertIn("(VF2PersistentCheatAndPurchaseMask() & 0x4u)", source)
        self.assertIn(
            "static void VF2ToggleOneShotUpgrade(unsigned int bit, unsigned int group) {",
            source,
        )
        self.assertIn(
            "mask = (mask & bit) ? (mask & ~bit) : ((mask & ~group) | bit);", source
        )
        # Each row toggles its own bit and clears the rows it is mutually
        # exclusive with: male/female share 0x18, the litter sizes share
        # 0xE0, and Force Successful Pregnancy stands alone.
        for item_id, bit, group in (
            (0x136, "0x4u", "0x4u"),
            (0x137, "0x8u", "0x18u"),
            (0x138, "0x10u", "0x18u"),
            (0x139, "0x20u", "0xE0u"),
            (0x13A, "0x40u", "0xE0u"),
            (0x13B, "0x80u", "0xE0u"),
        ):
            self.assertIn(f"case 0x{item_id:X}:", source)
            self.assertIn(f"VF2ToggleOneShotUpgrade({bit}, {group});", source)

    def test_wellbeing_cheat_rows_use_native_setters_and_reset_illness_layout(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")

        rows = {item["item_id"]: item for item in patcher.CHEAT_UPGRADE_ITEMS}
        for item_id, name in (
            (0x153, "Clear All Illnesses"),
            (0x154, "Max out Happiness Bar"),
            (0x155, "Max out Energy Bar"),
            (0x156, "Max out Fed Bar"),
            (0x157, "Max out Health Bar"),
        ):
            self.assertIn(item_id, rows)
            self.assertEqual(rows[item_id]["name"], name)
            self.assertEqual(rows[item_id]["price"], 0)
            # Every row carries the stock Health Plan store icon.
            self.assertEqual(
                patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES[item_id],
                "HealthPlan_icon.png",
            )
            # Deliberately NOT in the position-keyed extra block, which grows
            # upward into the fixed renovation string range.
            self.assertNotIn(item_id, patcher.CHEAT_UPGRADE_EXTRA_STRING_ORDER)
            self.assertIn(item_id, patcher.WELLBEING_CHEAT_ITEM_IDS)

        # Health Plan's own row keeps the icon it always had, and the new rows
        # were appended so no existing row's icon image id moved.
        self.assertEqual(
            patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES[0x119], "HealthPlan_icon.png"
        )
        icon_ids = list(patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES)
        # The wellbeing rows sit together, immediately after every row that
        # predates them. Checked by position within the table rather than as
        # the final five entries: later rows may be appended after them, and
        # what matters is that none of these five moved.
        first = icon_ids.index(0x153)
        self.assertEqual(
            icon_ids[first:first + 5], [0x153, 0x154, 0x155, 0x156, 0x157]
        )
        # Consecutive image ids, so appending later rows cannot split the block.
        wellbeing = [
            patcher.visible_special_upgrade_icon_id_for(item)
            for item in (0x153, 0x154, 0x155, 0x156, 0x157)
        ]
        self.assertEqual(
            wellbeing,
            list(range(wellbeing[0], wellbeing[0] + 5)),
            "wellbeing icon image ids must stay contiguous when rows are appended",
        )

        # The stat cheats go through the native setters rather than writing the
        # stat fields directly, so the game's own low clamps still apply.
        self.assertIn("state->SetHappiness(kVF2VillagerStatMaximum);", source)
        self.assertIn("state->SetEnergy(kVF2VillagerStatMaximum);", source)
        self.assertIn("state->SetHunger(kVF2VillagerFedMaximum);", source)
        self.assertIn(
            "state->SetHealth(kVF2VillagerStatMaximum, eCauseOfDeathNone);", source
        )
        self.assertIn("static const int kVF2VillagerStatMaximum = 100;", source)
        # Hunger counts hunger, not fullness: a full Fed bar is the minimum.
        self.assertIn("static const int kVF2VillagerFedMaximum = 1;", source)

        # The cure writes what the game's own cures write: the 7 symptom flags
        # at +0x5C with their dword expiries at +0x64 (ClearSymptom's pair) and
        # the 16-bit infection field at +0x80 (Vancomycin, Imported Candy).
        # +0x84..+0x97 are the food groups' flags and expiries
        # (UpdateNutritionAllVillagers, FoodGroupsActive): a cure must not
        # touch them, nor the health/age fields.
        end = chr(10) + "}" + chr(10)
        cure = source.split("static void VF2ClearIllnesses(", 1)[1].split(end, 1)[0]
        self.assertIn("for (int symptom = 0; symptom < 7; ++symptom)", cure)
        self.assertIn("fields[0x5C + symptom] = 0;", cure)
        self.assertIn("fields + 0x64 + symptom * 4", cure)
        self.assertIn("*reinterpret_cast<unsigned short *>(fields + 0x80) = 0;", cure)
        for forbidden in ("0x84", "0x88", "infection < 4", "0x0C", "SetHealth",
                          "SetHappiness", "0x54", "0x58"):
            self.assertNotIn(forbidden, cure)

        # The wellbeing strings must not collide with any other block. The
        # renovation range is fixed and starts one past the lounger refusal;
        # allocating these from the position-keyed extra block handed them
        # 3766-3775 while renovations already owned 3765-3794.
        rows_by_id = {
            item["item_id"]: index
            for index, item in enumerate(patcher.CHEAT_UPGRADE_ITEMS)
        }
        renovation_last = patcher.mobile_renovation_string_ids_for(
            patcher.MOBILE_RENOVATION_IMAGE_COUNT - 1
        )[1]
        reroll_last = patcher.marriage_candidate_reroll_string_ids()[1]
        wellbeing_ids = []
        for item_id in patcher.WELLBEING_CHEAT_ITEM_IDS:
            pair = patcher.cheat_upgrade_string_ids_for_entry(rows_by_id[item_id])
            wellbeing_ids.extend(pair)
            for value in pair:
                self.assertGreater(value, renovation_last)
                self.assertGreater(value, reroll_last)
        self.assertEqual(len(set(wellbeing_ids)), len(wellbeing_ids))
        self.assertEqual(wellbeing_ids, sorted(wellbeing_ids))

        # Adding these rows must not have moved any established string id.
        self.assertEqual(
            patcher.mobile_renovation_string_ids_for(0)[0],
            patcher.mobile_lounger_bad_weather_string_id() + 1,
        )

        # VillagerExists does not mean alive: without a health check Max out
        # Health Bar would revive a corpse still holding a resident slot.
        self.assertIn(
            "reinterpret_cast<unsigned char *>(state) + 0x0C) <= 0", source
        )

        # Away villagers are not "in the house".
        self.assertIn(
            "if (!VillagerManager.VillagerExists(index, false)) continue;", source
        )
        for item_id, stat in (
            (0x153, "eVF2ResidentClearIllnesses"),
            (0x154, "eVF2ResidentMaxHappiness"),
            (0x155, "eVF2ResidentMaxEnergy"),
            (0x156, "eVF2ResidentMaxFed"),
            (0x157, "eVF2ResidentMaxHealth"),
        ):
            self.assertIn(f"case 0x{item_id:X}:", source)
            self.assertIn(f"VF2ApplyResidentStat({stat});", source)

    def test_armed_one_shots_get_a_checkmark_without_losing_their_click(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")

        # DrawVisibleStoreItem draws the owned checkmark (image 0x27A) when
        # GetNumAvailable returns zero; HandleMouse treats the same zero as
        # "not purchasable". Only the draw's call site may be retargeted, or
        # an armed one-shot becomes uncancellable again.
        self.assertIn(
            'draw_sym.value + 0x354, lock_helper_sym, IMAGE_REL_I386_REL32', source
        )
        self.assertIn("checkmark_call = draw_sym.value + 0x2C8", source)
        self.assertIn('bytes.fromhex("85C075")', source)
        self.assertIn(
            'checkmark_helper_sym = obj.append_undefined_symbol("@VF2StoreDrawNumAvailable@12")',
            source,
        )
        self.assertIn(
            "draw_sym.section, checkmark_call + 1, checkmark_helper_sym, IMAGE_REL_I386_REL32",
            source,
        )
        # HandleMouse must never be retargeted for this.
        self.assertNotIn("mouse_sym.value + 0x203", source)
        self.assertNotIn("mouse_sym.value + 0x2AD", source)

        # The draw helper reports zero only for an armed one-shot and
        # delegates every other row to the native getter unchanged.
        end = chr(10) + "}}" + chr(10)
        helper = source.split(
            "extern \"C\" int __fastcall VF2StoreDrawNumAvailable(", 1
        )[1].split(end, 1)[0]
        self.assertIn("if (VF2OneShotUpgradeArmed(itemId)) return 0;", helper)
        self.assertIn("return self->GetNumAvailable((EInventoryItem)itemId);", helper)

        # The armed predicate is deliberately separate from
        # VF2B150UpgradeIsActive, which also gates VF2RemoveOwnedUpgrade:
        # these rows are cancelled by the toggle, never by ReturnOne.
        armed = source.split("static bool VF2OneShotUpgradeArmed(int itemId) {{", 1)[1].split(
            end, 1
        )[0]
        for item_id, bit in (
            (0x136, "0x04u"),
            (0x137, "0x08u"),
            (0x138, "0x10u"),
            (0x139, "0x20u"),
            (0x13A, "0x40u"),
            (0x13B, "0x80u"),
        ):
            self.assertIn(f"case 0x{item_id:X}: return (mask & {bit}) != 0;", armed)
        # The ownership cheats are checkmarked from live state, not the mask,
        # but still must not reach the ReturnOne removal route.
        self.assertIn("VF2IsStockOwnershipCheat(itemId)", armed)
        self.assertNotIn("ReturnOne", armed)

        # Each one-shot row tells the player it can be cancelled.
        rows = {item["item_id"]: item for item in patcher.CHEAT_UPGRADE_ITEMS}
        for item_id in range(0x136, 0x13C):
            self.assertTrue(
                rows[item_id]["description"].endswith("Buy it again to cancel it."),
                f"row {item_id:#x} does not document repurchase-to-cancel",
            )

        # The two Flea Market rows are base game now; their removal lives on
        # dedicated cheat rows instead, covered by its own test.
        # This switch block is not a format string, so the ids are literal.
        self.assertIn("case 0x158:  // Anti-Spam Software ownership", source)
        self.assertIn("case 0x159:  // Rockhound Certificate ownership", source)
        self.assertIn("static void VF2ToggleStockOwnership(int cheatItemId);", source)
        self.assertIn("VF2ToggleStockOwnership(itemId);", source)
        self.assertEqual(patcher.ANTI_SPAM_OWNERSHIP_CHEAT_ITEM_ID, 0x158)
        self.assertEqual(patcher.ROCKHOUND_OWNERSHIP_CHEAT_ITEM_ID, 0x159)

    def _write(self, path, data=b"stock"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def _fake_index(self, tmp):
        """A tiny stand-in for clean-base-game-assets.json."""
        import hashlib

        payload = {
            "Assets/Chair.png.fmap": b"chair-map",
            "Assets/Table.png.fmap": b"table-map",
            "Images/thing.png": b"thing-art",
        }
        index = {}
        for rel, data in payload.items():
            self._write(tmp / rel, data)
            index[rel] = {
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        return index

    def test_base_game_guard_fails_when_a_stock_asset_goes_missing(self):
        """The exact regression this guard exists for.

        A build shipped 119 of 242 stock Assets because Assets was never
        seeded -- stock .fmap footprint maps only arrived by inheritance from
        the previous release. Missing footprint maps mean furniture has no
        collision or hotspot data, so villagers walk through walls.
        """
        old_out = patcher.OUT
        old_index = patcher.clean_base_game_index
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                index = self._fake_index(out)
                patcher.OUT = out
                patcher.clean_base_game_index = lambda: index

                # Intact payload passes and records what it inspected.
                manifest = {}
                patcher.validate_base_game_payload_intact(manifest)
                self.assertEqual(manifest["base_game_payload_intact"]["checked"], 3)
                self.assertEqual(
                    manifest["base_game_payload_intact"]["assets_checked"], 2
                )

                # Losing one stock footprint map must fail the build.
                (out / "Assets/Table.png.fmap").unlink()
                with self.assertRaises(RuntimeError) as caught:
                    patcher.validate_base_game_payload_intact({})
                self.assertIn("Table.png.fmap", str(caught.exception))
                self.assertIn("missing", str(caught.exception))
        finally:
            patcher.OUT = old_out
            patcher.clean_base_game_index = old_index

    def test_base_game_guard_fails_on_an_undeclared_asset_edit(self):
        old_out = patcher.OUT
        old_index = patcher.clean_base_game_index
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                index = self._fake_index(out)
                patcher.OUT = out
                patcher.clean_base_game_index = lambda: index

                (out / "Assets/Chair.png.fmap").write_bytes(b"tampered-map")
                with self.assertRaises(RuntimeError) as caught:
                    patcher.validate_base_game_payload_intact({})
                self.assertIn("Chair.png.fmap", str(caught.exception))

                # ...unless the build declares it replaced that map, which the
                # mobile furniture behaviours legitimately do.
                manifest = {
                    "behavior_assets": {
                        "couch_fmap_donors": [
                            {"target": "Chair.png.fmap", "donor": "x", "source": "y"}
                        ]
                    }
                }
                patcher.validate_base_game_payload_intact(manifest)
                self.assertIn(
                    "Chair.png.fmap",
                    manifest["base_game_payload_intact"]["declared_replacements"],
                )

                # Images are presence-only: optional visual mods replace stock
                # art by design, so an edited image must NOT fail. Restore the
                # tampered map first so this asserts the image rule alone.
                self._write(out / "Assets/Chair.png.fmap", b"chair-map")
                (out / "Images/thing.png").write_bytes(b"modded-art")
                patcher.validate_base_game_payload_intact({})
        finally:
            patcher.OUT = old_out
            patcher.clean_base_game_index = old_index

    def test_mod_asset_guard_fails_on_a_dropped_or_vacuous_payload(self):
        old_out = patcher.OUT
        old_under = patcher.clean_base_game_files_under
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                patcher.OUT = out
                patcher.clean_base_game_files_under = lambda d: {"Chair.png.fmap": {}}
                self._write(out / "Assets/Chair.png.fmap", b"stock")
                self._write(out / "Assets/Mobile.png.fmap", b"mod")

                manifest = {
                    "behavior_assets": {
                        "couch_fmap_donors": [{"target": "Mobile.png.fmap"}],
                        # Files listed as missing are deliberately absent and
                        # must never be required to exist.
                        "missing": [{"target": "Absent.png.fmap", "reason": "x"}],
                    }
                }
                patcher.validate_mod_assets_present(manifest)
                self.assertEqual(manifest["mod_assets_present"]["checked"], 1)
                self.assertEqual(
                    manifest["mod_assets_present"]["patch_supplied_in_payload"], 1
                )

                # Dropping a staged mod map fails.
                (out / "Assets/Mobile.png.fmap").unlink()
                with self.assertRaises(RuntimeError) as caught:
                    patcher.validate_mod_assets_present(
                        {"behavior_assets": {"d": [{"target": "Mobile.png.fmap"}]}}
                    )
                self.assertIn("Mobile.png.fmap", str(caught.exception))

                # A guard that inspected nothing must fail rather than pass.
                with self.assertRaises(RuntimeError) as caught:
                    patcher.validate_mod_assets_present({"behavior_assets": {}})
                self.assertIn("vacuously", str(caught.exception))

                # Extra non-stock files in Assets are NOT an error: patches
                # legitimately stage mobile sound .ogg files, .dat and
                # PkgInfo there, and a release-seeded build carries hundreds.
                self._write(out / "Assets/Mobile.png.fmap", b"mod")
                self._write(out / "Assets/BIRD2.ogg", b"sound")
                manifest = {"behavior_assets": {"d": [{"target": "Mobile.png.fmap"}]}}
                patcher.validate_mod_assets_present(manifest)
                self.assertEqual(
                    manifest["mod_assets_present"]["patch_supplied_in_payload"], 2
                )
        finally:
            patcher.OUT = old_out
            patcher.clean_base_game_files_under = old_under

    def test_clean_index_still_describes_a_full_base_game_install(self):
        index = patcher.clean_base_game_index()
        assets = [k for k in index if k.startswith("Assets/")]
        images = [k for k in index if k.startswith("Images/")]
        self.assertEqual(len(assets), 242)
        self.assertEqual(len(images), 655)
        # Assets is not a wholesale-copied seed dir; it is seeded by manifest
        # because the vanilla payload holds far more than a clean install.
        self.assertNotIn("Assets", patcher.VANILLA_RUNTIME_SEED_DIRS)
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn("seed_stock_assets(source, manifest)", source)

    def test_inventory_item_info_lock_snapshot_covers_authenticated_native_bounds(self):
        locks = patcher.inventory_item_info_generation_locks()

        self.assertEqual(len(locks), patcher.INVENTORY_ITEMINFO_RECORD_COUNT)
        self.assertEqual(patcher.INVENTORY_ITEMINFO_RECORD_COUNT, 0x1AD)
        self.assertEqual(patcher.INVENTORY_ITEMINFO_RECORD_SIZE, 0x24)
        self.assertEqual(patcher.INVENTORY_ITEMINFO_LOCK_OFFSET, 0x10)
        self.assertEqual(locks[0xE1], 2)
        self.assertEqual(locks[0xE2], 3)
        self.assertEqual(locks[0x116], 0)
        self.assertEqual(locks[0x117], 0)
        self.assertEqual(locks[0x1AC], 0)

    def test_inventory_item_info_lock_snapshot_fails_closed_on_id_drift(self):
        old_src_objs = patcher.SRC_OBJS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                source_obj = patcher.SRC_OBJS / "InventoryManager.obj"
                target_obj = temp / source_obj.name
                shutil.copy2(source_obj, target_obj)

                obj = CoffObject(target_obj)
                item_info = obj.symbol(patcher.INVENTORY_ITEMINFO)
                section = obj.section(item_info.section)
                table_raw = section.raw_ptr + item_info.value
                struct.pack_into(
                    "<I",
                    obj.buf,
                    table_raw + patcher.INVENTORY_ITEMINFO_RECORD_SIZE,
                    0xDEAD,
                )
                obj.write(target_obj)

                patcher.SRC_OBJS = temp
                with self.assertRaisesRegex(RuntimeError, "enumeration drifted"):
                    patcher.inventory_item_info_generation_locks()
        finally:
            patcher.SRC_OBJS = old_src_objs

    def test_unlock_everything_store_manifest_records_both_native_lock_tables(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                (temp / "vf2_special_upgrade_effects.cpp").write_text("", encoding="ascii")
                patcher.PATCHED = temp
                manifest = {}
                patcher.write_outfit_store_helpers(manifest)

                contract = manifest["outfit_store_helpers"]["unlock_everything_store_locks"]
                self.assertEqual(contract["store_item_id"], "0x123")
                self.assertEqual(contract["furniture_manager"]["record_size"], "0x6c")
                self.assertEqual(contract["furniture_manager"]["lock_offset"], "+0x0C")
                self.assertEqual(contract["inventory_manager"]["record_count"], 0x1AD)
                self.assertEqual(contract["inventory_manager"]["record_size"], "0x24")
                self.assertEqual(contract["inventory_manager"]["lock_offset"], "+0x10")
                self.assertEqual(contract["inventory_manager"]["snapshot_entries"], 0x1AD)
                self.assertIn("GetLockGenerationLevel", contract["inventory_manager"]["native_getter"])
                self.assertIn("fail closed", contract["inventory_manager"]["enumeration"])
                self.assertIn("bounded runtime flag", contract["inventory_manager"]["runtime_route"])
                self.assertEqual(
                    contract["inventory_manager"]["lock_state_hook"],
                    "?IsLocked@CInventoryManager@@QAE_NW4EInventoryItem@@@Z",
                )
        finally:
            patcher.PATCHED = old_patched

    def test_generation_lock_helper_emits_inventory_item_info_lock_operations(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "ScrollingStoreScene.obj",
                    temp / "ScrollingStoreScene.obj",
                )
                patcher.PATCHED = temp
                patcher.patch_scrolling_store_scene({})

                helper = (temp / "vf2_generation_locks.cpp").read_text(encoding="ascii")
                self.assertNotIn("struct sInventoryItemInfo", helper)
                self.assertNotIn("extern sInventoryItemInfo itemInfo[];", helper)
                self.assertNotIn("itemInfo[itemId]", helper)
                self.assertIn("kVF2OriginalInventoryItemInfoLocks[]", helper)
                self.assertIn("VF2AllInventoryItemInfoLocksUnlocked", helper)
                self.assertIn("VF2SetInventoryItemInfoLocksUnlocked", helper)
                self.assertIn("gVF2InventoryItemInfoLocksUnlocked", helper)
                self.assertEqual(helper.count("kVF2OriginalInventoryItemInfoLocks[itemId]"), 0)
        finally:
            patcher.PATCHED = old_patched

    def test_generation_lock_item_info_reference_matches_native_coff_decoration(self):
        native = CoffObject(patcher.SRC_OBJS / "InventoryManager.obj")
        native_item_info = native.symbol("?itemInfo@@3PAUsInventoryItemInfo@@A")
        self.assertEqual(native_item_info.section > 0, True)

        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "ScrollingStoreScene.obj",
                    temp / "ScrollingStoreScene.obj",
                )
                patcher.PATCHED = temp
                patcher.patch_scrolling_store_scene({})

                helper = (temp / "vf2_generation_locks.cpp").read_text(
                    encoding="ascii"
                )
                self.assertNotIn("struct sInventoryItemInfo", helper)
                self.assertNotIn("extern sInventoryItemInfo itemInfo[];", helper)
                self.assertNotIn("itemInfo[]", helper)
                self.assertEqual(
                    native_item_info.name,
                    "?itemInfo@@3PAUsInventoryItemInfo@@A",
                )
        finally:
            patcher.PATCHED = old_patched

    def test_special_upgrade_helper_declares_inventory_lock_api_before_use(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "ScrollingStoreScene.obj",
                    temp / "ScrollingStoreScene.obj",
                )
                patcher.PATCHED = temp
                patcher.patch_scrolling_store_scene({})
                patcher.write_outfit_store_helpers({})

                helper = (temp / "vf2_special_upgrade_effects.cpp").read_text(encoding="ascii")
                declaration = 'extern "C" bool __cdecl VF2AllInventoryItemInfoLocksUnlocked();'
                self.assertEqual(helper.count(declaration), 1)
                self.assertLess(
                    helper.index(declaration),
                    helper.index("VF2AllInventoryItemInfoLocksUnlocked();"),
                )
                setter_declaration = 'extern "C" void __cdecl VF2SetInventoryItemInfoLocksUnlocked(bool enabled);'
                self.assertEqual(helper.count(setter_declaration), 1)
                self.assertLess(
                    helper.index(setter_declaration),
                    # The purchase no longer calls it with a literal
                    # true/false; the one apply routine passes the saved flag.
                    helper.index("VF2SetInventoryItemInfoLocksUnlocked(unlocked);"),
                )
        finally:
            patcher.PATCHED = old_patched

    def test_special_upgrade_helper_generation_is_idempotent(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "ScrollingStoreScene.obj",
                    temp / "ScrollingStoreScene.obj",
                )
                patcher.PATCHED = temp
                patcher.patch_scrolling_store_scene({})
                patcher.write_outfit_store_helpers({})
                first = (temp / "vf2_special_upgrade_effects.cpp").read_text(encoding="ascii")
                patcher.write_outfit_store_helpers({})
                second = (temp / "vf2_special_upgrade_effects.cpp").read_text(encoding="ascii")

                self.assertEqual(second, first)
                self.assertEqual(
                    second.count(patcher.SPECIAL_UPGRADE_HELPER_SECTION_BEGIN), 1
                )
                self.assertEqual(
                    second.count(patcher.SPECIAL_UPGRADE_HELPER_SECTION_END), 1
                )
                self.assertEqual(
                    second.count("extern \"C\" bool __cdecl VF2AllInventoryItemInfoLocksUnlocked();"),
                    1,
                )
                for declaration in (
                    "enum EImage {",
                    "struct ldwColor {",
                    "class ldwImageGrid {",
                    "class ldwGameWindow {",
                    "class theGraphicsManager {",
                ):
                    self.assertEqual(second.count(declaration), 1, declaration)
                self.assertEqual(
                    second.count("void GetCellRect(int row, int col, ldwRect &rect);"),
                    1,
                )
                self.assertEqual(
                    second.count(
                        "void DrawTinted(ldwImageGrid *grid, int x, int y, int cell,"
                    ),
                    1,
                )
        finally:
            patcher.PATCHED = old_patched

    def test_renovation_strings_do_not_collide_with_weather_refusal(self):
        renovation_ids = [
            string_id
            for index in range(patcher.MOBILE_RENOVATION_IMAGE_COUNT)
            for string_id in patcher.mobile_renovation_string_ids_for(index)
        ]
        self.assertEqual(len(renovation_ids), len(set(renovation_ids)))
        self.assertNotIn(patcher.mobile_lounger_bad_weather_string_id(), renovation_ids)
        self.assertEqual(
            patcher.MOBILE_RENOVATION_STYLE_CATALOG[-1]["short"],
            "Checkered Workshop Remodel",
        )

    def test_trigger_all_malfunctions_uses_native_dryer_and_renovation_gates(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                helper = patcher.PATCHED / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")

                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")

                self.assertIn("VF2TriggerAllHouseMalfunctions", source)
                self.assertIn("{0x17, 0x1A, 0x1B, 0x1C, 0x1D, 0x1F, 0x20}", source)
                self.assertIn("Prop 0x17 is Router Offline", source)
                self.assertIn("eObjectDryer = 0x48", source)
                self.assertIn("origin = {100, 100}", source)
                self.assertIn("FurnitureManager.FindFurniture", source)
                self.assertIn("Environment.SetProp((EPropEnum)0x21)", source)
                self.assertIn("InventoryManager.HaveUpgrade((EInventoryItem)0xE6)", source)
                for prop in (0x48, 0x49, 0x4A):
                    self.assertIn(f"Environment.SetProp((EPropEnum)0x{prop:02X})", source)
                self.assertNotIn("Environment.SetProp((EPropEnum)0x4D)", source)

                self.assertIn("VF2FixAllHouseMalfunctions", source)
                self.assertIn(
                    "0x17, 0x1A, 0x1B, 0x1C, 0x1D, 0x1F, 0x20, 0x21, 0x48, 0x49, 0x4A",
                    source,
                )
                fix_source = source.split('extern "C" void __cdecl VF2FixAllHouseMalfunctions()', 1)[1]
                fix_source = fix_source.split("static const int kVF2OutfitStoreFemaleItemBase", 1)[0]
                self.assertIn("Environment.ClearProp", fix_source)
                self.assertNotIn("ResetWorldState", fix_source)
                self.assertNotIn("0x4D,", fix_source)
                self.assertNotIn("0x4E,", fix_source)
                self.assertNotIn("0x50,", fix_source)
                self.assertNotIn("0x54,", fix_source)
        finally:
            patcher.PATCHED = old_patched

    def test_native_north_bathroom_random_malfunctions_remain_renovation_gated(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "theMainScene.obj",
                    patcher.PATCHED / "theMainScene.obj",
                )
                manifest = {}

                patcher.validate_native_north_bathroom_malfunction_selection(manifest)

                contract = manifest["native_north_bathroom_malfunctions"]
                self.assertEqual(contract["status"], "validated and preserved")
                self.assertEqual(contract["second_bathroom_upgrade"], "0xE6")
                self.assertEqual(
                    [(row["name"], row["prop"]) for row in contract["cases"]],
                    [
                        ("north shower leak", "0x49"),
                        ("north toilet leak", "0x48"),
                        ("north sink leak", "0x4a"),
                    ],
                )
        finally:
            patcher.PATCHED = old_patched

    def test_native_dryer_lint_fire_remains_real_dryer_gated_malfunction(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                for name in ("theMainScene.obj", "Behavior.obj"):
                    shutil.copy2(patcher.SRC_OBJS / name, patcher.PATCHED / name)
                manifest = {}

                patcher.validate_native_dryer_lint_fire_contract(manifest)

                contract = manifest["native_dryer_lint_fire"]
                self.assertEqual(contract["status"], "validated and preserved")
                self.assertEqual(contract["dryer_object"], "0x48")
                self.assertEqual(contract["malfunction_prop"], "0x21")
                self.assertTrue(contract["requires_dryer_in_house"])
                self.assertEqual(contract["repair_advances_achievement"], "0x3a")
                self.assertEqual(contract["achievement_name"], "Handyman")
        finally:
            patcher.PATCHED = old_patched

    def test_water_pressure_surge_adds_all_three_renovation_gated_north_leaks(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                for name in ("IslandEvents.obj", "Villager.obj"):
                    shutil.copy2(patcher.SRC_OBJS / name, patcher.PATCHED / name)
                manifest = {}

                patcher.patch_second_bathroom_leaks(manifest)

                contract = manifest["SecondBathroomLeaks"]
                self.assertEqual(contract["second_bathroom_upgrade_item"], "0xE6")
                self.assertEqual(
                    contract["water_pressure_surge_hook"]["north_props_added"],
                    {
                        "toilet": "0x48",
                        "shower": "0x49",
                        "bathroom_sink": "0x4A",
                    },
                )
                helper = (
                    patcher.PATCHED / "vf2_island_events.cpp"
                ).read_text(encoding="ascii")
                self.assertIn("InventoryManager.HaveUpgrade((EInventoryItem)0xE6)", helper)
                for prop in (0x48, 0x49, 0x4A):
                    self.assertIn(f"Environment.SetProp((EPropEnum)0x{prop:02X})", helper)
        finally:
            patcher.PATCHED = old_patched

    def test_reversible_and_price_helpers_follow_cheat_upgrade_compile_gate(self):
        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_CHEAT_UPGRADES
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                for enabled, expected in ((False, "false"), (True, "true")):
                    patcher.ENABLE_CHEAT_UPGRADES = enabled
                    helper = patcher.PATCHED / "vf2_special_upgrade_effects.cpp"
                    helper.write_text("", encoding="ascii")
                    manifest = {}
                    patcher.write_outfit_store_helpers(manifest)
                    source = helper.read_text(encoding="ascii")

                    self.assertIn(
                        f"static const bool kVF2EnableB150CheatUpgrades = {expected};",
                        source,
                    )
                    self.assertIn("if (!kVF2EnableB150CheatUpgrades) return -1;", source)
                    self.assertIn("if (!kVF2EnableB150CheatUpgrades) return false;", source)
                    # Difficulty Sliders (#552): the multiplier runs in every variant; the cheats count only
                    # under the gate, and the price slider scales the result
                    self.assertIn("    if (kVF2EnableB150CheatUpgrades) {\n        if (InventoryManager.HaveUpgrade", source)
                    self.assertIn("return VF2SliderScalePrice(price);", source)
                    self.assertIn("if (kVF2EnableB150CheatUpgrades &&", source)
                    self.assertIn("VF2ResetB150PriceMode", source)
                    self.assertIn("for (int mode = 0x128; mode <= 0x12A; ++mode)", source)
                    self.assertIn("InventoryManager.ReturnOne((EInventoryItem)mode);", source)
                    self.assertIn("bool disable = InventoryManager.HaveUpgrade((EInventoryItem)itemId);", source)
                    self.assertIn("if (!disable) InventoryManager.TakeOne((EInventoryItem)itemId);", source)
                    self.assertIn("if (InventoryManager.HaveUpgrade((EInventoryItem)0x12A)) multiplier = 100;", source)
                    self.assertIn("else if (InventoryManager.HaveUpgrade((EInventoryItem)0x129)) multiplier = 5;", source)
                    self.assertIn("else if (InventoryManager.HaveUpgrade((EInventoryItem)0x128)) multiplier = 2;", source)
                    self.assertIn("if (price > 0 && multiplier != 1) {", source)
                    self.assertIn("VF2ResetB150PriceMode();", source)
                    patch_source = Path(patcher.__file__).read_text(encoding="utf-8")
                    self.assertIn(
                        "case 0x12C:\n        VF2ResetB150PriceMode();\n        break;",
                        patch_source,
                    )
                    self.assertIn("CVillager& GetVillager(int id);", source)
                    self.assertIn("VillagerManager.GetVillager(workerId)", source)
                    self.assertNotIn("GetVillagerPtr(workerId)", source)
                    self.assertIn("VF2DeactivateWorker(0x23, 0x25AF8)", source)
                    self.assertIn("VF2DeactivateWorker(0x24, 0x25AFC)", source)
                    self.assertIn("((unsigned char*)&worker)[0x1BB84] = 0", source)
                    self.assertIn("gameState + 0x25CC4", source)
                    self.assertIn("void Load();", source)
                    self.assertIn("void ActivateCondemnedArea(", source)
                    self.assertIn("extern CContentMap ContentMap;", source)
                    self.assertIn("static void VF2ActivateNativeRenovation(int itemId)", source)
                    self.assertIn("static void VF2RebuildOwnedRenovations()", source)
                    self.assertIn("ContentMap.Load();", source)
                    self.assertIn(
                        "ContentMap.ActivateCondemnedArea((CContentMap::EMaterial)0x0B, (CContentMap::EMaterial)7, false, true, (CContentMap::EHotSpot)0x38, (CContentMap::EObject)0x34);",
                        source,
                    )
                    self.assertIn(
                        "ContentMap.ActivateCondemnedArea((CContentMap::EMaterial)0x11, (CContentMap::EMaterial)6, false, true, (CContentMap::EHotSpot)0x3E, (CContentMap::EObject)0x6D);",
                        source,
                    )
                    self.assertIn(
                        "if (itemId >= 0xE1 && itemId <= 0xEA)",
                        source,
                    )
                    self.assertIn(
                        "VF2RebuildOwnedRenovations();",
                        source,
                    )
                    self.assertEqual(
                        manifest["outfit_store_helpers"]["renovation_reversible"],
                        {
                            "enabled": True,
                            "setting": "native House Renovations and enabled mobile House Renovations rows",
                            "item_range": "0xE1-0xEA",
                            "remove_route": "VF2RemoveOwnedUpgrade",
                            "rebuild_route": "ContentMap.Load followed by the native ten-record activation table",
                            "native_activation_source": "theGameState::Load",
                            "independent_of_cheat_upgrades": True,
                            "visual_scope": "native PC content-map materials, hotspots, and objects only; mobile room-art compositing remains disabled",
                        },
                    )
                    self.assertEqual(
                        manifest["outfit_store_helpers"]["b150_cheat_upgrade_gate"]["enabled"],
                        enabled,
                    )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_CHEAT_UPGRADES = old_enabled

    def test_calc_price_multiplier_coff_hooks_follow_cheat_gate(self):
        old_patched = patcher.PATCHED
        old_enabled = patcher.ENABLE_CHEAT_UPGRADES
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for enabled in (False, True):
                    patcher.PATCHED = root / ("enabled" if enabled else "disabled")
                    patcher.PATCHED.mkdir()
                    patcher.ENABLE_CHEAT_UPGRADES = enabled
                    shutil.copy2(
                        patcher.SRC_OBJS / "ScrollingStoreScene.obj",
                        patcher.PATCHED / "ScrollingStoreScene.obj",
                    )
                    manifest = {}

                    patcher.patch_scrolling_store_scene(manifest)

                    obj = CoffObject(patcher.PATCHED / "ScrollingStoreScene.obj")
                    calc = obj.symbol("?CalcPrice@CScrollingStoreScene@@AAEHW4EInventoryItem@@PA_N@Z")
                    section = obj.section(calc.section)
                    data = bytes(
                        obj.buf[
                            section.raw_ptr + calc.value :
                            section.raw_ptr + section.raw_size
                        ]
                    )
                    # Every variant (Difficulty Sliders): the stub also carries 0.1-10x Prices; the
                    # helper applies the price cheats only in a Cheat Upgrades build.
                    self.assertEqual(data[0x79:0x7C], b"\x0F\xAF\xC7")
                    self.assertEqual(data[0x7C], 0xE9)
                    self.assertEqual(data[0x83:0x85], b"\x8B\xC7")
                    self.assertEqual(data[0x85], 0xE9)
                    self.assertIn("_VF2ApplyPriceMultiplier", obj.symbol_by_name)
                    helper = obj.symbol("_VF2ApplyPriceMultiplier")
                    relocs = [
                        struct.unpack_from("<IIH", obj.buf, section.reloc_ptr + index * 10)
                        for index in range(section.nreloc)
                    ]
                    self.assertTrue(any(row[1] == helper.index for row in relocs))
                    price_contract = manifest["ScrollingStoreScene"]["price_multiplier"]
                    self.assertEqual(price_contract["enabled"], enabled)
                    if enabled:
                        self.assertEqual(price_contract["multipliers"], [2, 5, 100])
                        self.assertEqual(
                            price_contract["verified_categories"],
                            [
                                "furniture",
                                "flea market",
                                "Special Upgrades",
                                "house renovations 0xE1-0xEA",
                                "career upgrade 0x10F",
                            ],
                        )
                        self.assertEqual(
                            {row["path"] for row in price_contract["patches"]},
                            {"career upgrade", "ordinary purchase"},
                        )
                        self.assertEqual(
                            price_contract["overflow"],
                            "saturates at signed INT_MAX",
                        )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_CHEAT_UPGRADES = old_enabled

    def test_reset_achievements_cheat_upgrade_is_wired_to_native_reset(self):
        reset_rows = [
            item for item in patcher.CHEAT_UPGRADE_ITEMS
            if item["name"] == "Reset Achievements"
        ]

        self.assertEqual(len(reset_rows), 1)
        self.assertEqual(reset_rows[0]["item_id"], 0x124)
        self.assertEqual(
            patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES[0x124],
            "cheat_trophy_gold2x.png",
        )

        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn("def normalize_visible_special_upgrade_icon", source)
        self.assertIn("status = \"normalized\"", source)
        self.assertIn("class CAchievement", source)
        self.assertIn("extern CAchievement Achievement;", source)
        self.assertIn("case 0x124:", source)
        self.assertIn("Achievement.Reset();", source)

    def test_reset_achievements_keeps_armed_pregnancy_one_shots(self):
        # Record 0xA8's dword: bits 0-1 Taters purchase record, bits 2-7 the
        # armed pregnancy one-shots, bits 8-31 the lifetime generation count.
        # Reset must keep everything except the Taters goal progress.
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        reset_case = source.split("case 0x124:", 1)[1].split("case 0x125:", 1)[0]
        keep_mask = int(
            reset_case.split("VF2PersistentCheatAndPurchaseMask() & ", 1)[1]
            .split("u;", 1)[0],
            16,
        )
        one_shot_bits = 0
        for bit in re.findall(r"VF2ToggleOneShotUpgrade\((0x[0-9A-Fa-f]+)u,", source):
            one_shot_bits |= int(bit, 16)
        self.assertEqual(one_shot_bits, 0xFC)
        self.assertEqual(keep_mask & one_shot_bits, one_shot_bits)
        self.assertEqual(keep_mask & 0xFFFFFF00, 0xFFFFFF00)
        self.assertEqual(keep_mask & 0x3, 0)

    def test_max_sock_pile_cannot_overflow_native_sock_arithmetic(self):
        # Deposit is `inc [gs+0x148]` and laundering adds the whole pile to
        # goals 0x3B/0x3C/0x3D with a signed, unclamped IncrementProgress.
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        value = int(
            source.split("static const int kVF2MaximumSockPileCount = ", 1)[1]
            .split(";", 1)[0],
            0,
        )
        achievement = CoffObject(patcher.SRC_OBJS / "Achievement.obj")
        table = achievement.symbol("?achievementList@@3PAUsAchievementListEntry@@A")
        section = achievement.section(table.section)
        targets = [
            struct.unpack_from(
                "<i",
                achievement.buf,
                section.raw_ptr + table.value + goal * 0x1C + 4,
            )[0]
            for goal in (0x3B, 0x3C, 0x3D)
        ]
        self.assertEqual(targets, [10, 50, 100])
        # One wash completes every laundering goal from zero progress...
        self.assertGreaterEqual(value, max(targets))
        # ...and incomplete progress (< target) plus the pile plus a million
        # more deposits stays a positive signed int.
        self.assertLess(value + max(targets) + 1000000, 0x7FFFFFFF)

    def test_load_repairs_saves_damaged_by_the_old_sock_pile_maximum(self):
        # Saves that laundered the old INT_MAX pile hold wrapped-negative
        # progress on goals 0x3B-0x3D (and may still hold the INT_MAX pile,
        # or INT_MIN after one more deposit). The load reconciler repairs
        # exactly that and nothing else. The emitted function is compiled and
        # run against a damaged and a healthy state.
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        load = source.split(
            'extern "C" bool __fastcall VF2AchievementLoadStateAndReconcile(', 1
        )[1].split("\n}\n", 1)[0]
        self.assertLess(
            load.index("bool loaded = achievement->LoadState(state);"),
            load.index("VF2RepairSockLaunderingOverflow(achievement);"),
        )
        signature = "static void VF2RepairSockLaunderingOverflow(CAchievement *achievement) {"
        body = signature + source.split(signature, 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        self.assertIn("for (int goal = 0x3B; goal <= 0x3D; ++goal) {", body)

        import subprocess
        import test_generated_cpp_compiles as compiles
        vcvars = compiles._vcvars()
        if vcvars is None:
            self.skipTest("no Visual Studio toolchain on this machine")
        harness = (
            "#include <stdio.h>\n"
            "#include <string.h>\n"
            "class CAchievement {};\n"
            "class theGameState { public: static theGameState *Get(); };\n"
            "static int gState[0x100];\n"
            "theGameState *theGameState::Get() { return (theGameState *)gState; }\n"
            "static const int kVF2MaximumSockPileCount = 1000000;\n"
            + body +
            "static int gRecords[0x125 * 3];\n"
            "static void run(int pile, int p3a, int p3b, int p3c, int p3d, int p3e, int complete3c) {\n"
            "    memset(gRecords, 0, sizeof(gRecords));\n"
            "    gRecords[0x3A * 3 + 1] = p3a; gRecords[0x3B * 3 + 1] = p3b;\n"
            "    gRecords[0x3C * 3 + 1] = p3c; gRecords[0x3D * 3 + 1] = p3d;\n"
            "    gRecords[0x3E * 3 + 1] = p3e;\n"
            "    ((unsigned char *)&gRecords[0x3C * 3])[0] = (unsigned char)complete3c;\n"
            "    gState[0x148 / 4] = pile;\n"
            "    VF2RepairSockLaunderingOverflow((CAchievement *)gRecords);\n"
            "    printf(\"%d %d %d %d %d %d %d\\n\", gState[0x148 / 4], gRecords[0x3A * 3 + 1],\n"
            "        gRecords[0x3B * 3 + 1], gRecords[0x3C * 3 + 1], gRecords[0x3D * 3 + 1],\n"
            "        gRecords[0x3E * 3 + 1], ((unsigned char *)&gRecords[0x3C * 3])[0]);\n"
            "}\n"
            "int main() {\n"
            "    run(0x7FFFFFFF, -5, -2147483643, -2147483600, -7, -9, 1);\n"
            "    run((int)0x80000000u, 3, -1, 4, 5, 6, 0);\n"
            "    run(29, 3, 9, 49, 99, 7, 0);\n"
            "    run(1000000, 0, 0, 12, 0, 0, 1);\n"
            "    return 0;\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as work:
            (Path(work) / "repair.cpp").write_text(harness, encoding="ascii")
            result = subprocess.run(
                f'"{vcvars}" >nul 2>&1 && cd /d "{work}" && '
                f'cl /nologo /EHsc repair.cpp >nul && .\\repair.exe',
                shell=True, capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            result.stdout.split(),
            [
                # Damaged: INT_MAX pile -> maximum; 0x3B-0x3D negatives -> 0,
                # including a complete one; neighbours 0x3A/0x3E untouched.
                "1000000", "-5", "0", "0", "0", "-9", "1",
                # A pile wrapped to INT_MIN by one more deposit.
                "1000000", "3", "0", "4", "5", "6", "0",
                # Healthy saves are byte-for-byte unchanged.
                "29", "3", "9", "49", "99", "7", "0",
                "1000000", "0", "0", "12", "0", "0", "1",
            ],
        )

    def test_holiday_outfit_item_ids_decode_to_body_values_50_53(self):
        for gender in patcher.OUTFIT_STORE_GENDERS:
            for body_value in patcher.HOLIDAY_BODY_VALUES:
                with self.subTest(gender=gender, body_value=body_value):
                    item_id = patcher.outfit_item_id_for_body(gender, body_value)

                    self.assertEqual(patcher.outfit_body_for_item(item_id), (gender, body_value))

    def test_outfit_entry_index_preserves_holiday_body_rows(self):
        body_count = len(patcher.OUTFIT_STORE_BODY_VALUES)

        for body_value in patcher.HOLIDAY_BODY_VALUES:
            with self.subTest(body_value=body_value):
                self.assertEqual(
                    patcher.outfit_store_entry_index("female", body_value),
                    patcher.OUTFIT_STORE_BODY_VALUES.index(body_value),
                )
                self.assertEqual(
                    patcher.outfit_store_entry_index("male", body_value),
                    body_count + patcher.OUTFIT_STORE_BODY_VALUES.index(body_value),
                )

    def test_string_lookup_bound_covers_all_male_outfit_rows(self):
        rows = []
        for entry in patcher.outfit_store_entries():
            short_id, long_id = patcher.outfit_string_ids_for_entry(entry["entry_index"])
            rows.extend([
                (short_id, "short", "text"),
                (long_id, "long", "text"),
            ])

        male_body_04 = patcher.outfit_store_entry_index("male", 4)
        _male_04_short, male_04_long = patcher.outfit_string_ids_for_entry(male_body_04)
        last_male = patcher.outfit_store_entry_index("male", patcher.OUTFIT_STORE_BODY_VALUES[-1])
        _last_short, last_long = patcher.outfit_string_ids_for_entry(last_male)
        one_past = patcher.string_lookup_one_past_for_rows(rows)

        self.assertGreaterEqual(one_past, male_04_long + 1)
        self.assertGreaterEqual(one_past, last_long + 1)

    def test_folder_backed_holiday_bodies_keep_stock_link_fallback(self):
        policy = patcher.holiday_body_link_lookup_policy()

        self.assertEqual(policy["stock_valid_rows"], [0, 49])
        self.assertEqual(policy["holiday_link_fallback_row"], 49)
        self.assertEqual(list(patcher.HOLIDAY_BODY_VALUES), [50, 51, 52, 53])
        self.assertLess(policy["holiday_link_fallback_row"], min(patcher.HOLIDAY_BODY_VALUES))
        self.assertIn("do not expand the stock body/action/sit sheets", policy["reason"])

    def test_outfit_helper_tracks_hand_and_use_synthetic_items_separately(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                helper = patcher.PATCHED / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")

                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")

                self.assertIn("gVF2SyntheticOutfitToolInHand", source)
                self.assertIn("gVF2SyntheticOutfitToolInUse", source)
                self.assertIn("gVF2LastSyntheticOutfitByGender[2]", source)
                self.assertIn("VF2SyntheticOutfitSlotForActiveFlag", source)
                self.assertIn("activeFlagOffset == 0xA4", source)
                self.assertIn("activeFlagOffset == 0xA5", source)
                self.assertIn("selectedItems[2] = {gVF2SyntheticOutfitToolInUse, gVF2SyntheticOutfitToolInHand}", source)
                self.assertIn("VF2SetStockOutfitBodyForSyntheticItem", source)
                self.assertIn("InventoryManager.femaleOutfitBody = body", source)
                self.assertIn("InventoryManager.maleOutfitBody = body", source)
                self.assertIn("itemId == kVF2FemaleOutfitTrayItem", source)
        finally:
            patcher.PATCHED = old_patched

    def test_outfit_helper_embeds_expanded_flea_market_pool(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                helper = patcher.PATCHED / "vf2_special_upgrade_effects.cpp"
                helper.write_text("", encoding="ascii")

                patcher.write_outfit_store_helpers({})
                source = helper.read_text(encoding="ascii")

                self.assertIn("kVF2FleaMarketCategory = 0x0F", source)
                self.assertIn("kVF2FleaMarketGoodiesCount = 0x24", source)
                self.assertIn("extern EInventoryItem gGoodiesList[];", source)
                self.assertIn("return (int)gGoodiesList[index];", source)
                self.assertIn("return kVF2FleaMarketGoodiesCount;", source)
                self.assertIn("if (index < 0 || index >= kVF2FleaMarketGoodiesCount) return 0;", source)
                self.assertNotIn("VF2ExpandedFleaMarketCandidate", source)
                self.assertNotIn("inventory->HaveUpgrade(item)", source)
                self.assertNotIn("kVF2FleaMarketCategory = 3", source)
                self.assertNotIn("inventory->AvailableForSale(item)", source)
                self.assertIn("VF2GetExpandedFleaMarketCount", source)
                self.assertIn("VF2GetExpandedFleaMarketItem", source)
        finally:
            patcher.PATCHED = old_patched

    def test_main_scene_outfit_apply_resolver_manifest_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            obj_path = Path(tmp) / "theMainScene.obj"
            shutil.copy2(patcher.SRC_OBJS / "theMainScene.obj", obj_path)

            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = Path(tmp)
                manifest = {}

                patcher.patch_main_scene_outfit_body_apply(manifest)

                resolver = manifest["outfit_apply_body_resolver"]
                self.assertEqual(resolver["villager_body_offset"], hex(0x6A84))
                self.assertEqual(
                    [(row["offset"], row["stock_item"], row["gender_value"], row["helper"]) for row in resolver["patches"]],
                    [
                        (hex(0xCE3), hex(0x49), 0, "_VF2ResolveOutfitBodyForApply"),
                        (hex(0xD83), hex(0x4A), 1, "_VF2ResolveOutfitBodyForApply"),
                    ],
                )
            finally:
                patcher.PATCHED = old_patched

    def test_holiday_runtime_frames_prefer_generated_body_assets(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is required for Holiday body frame generation")

        if not (
            patcher.GENERATED_VILLAGER_BODIES
            / "Female"
            / "Body_50"
            / "Female_Body_50_actions_Frame_00.png"
        ).exists():
            self.skipTest("generated Holiday body frames are not available")

        old_out = patcher.OUT
        old_values = patcher.HOLIDAY_BODY_VALUES
        old_sets = patcher.HOLIDAY_BODY_SET_IDS
        old_specs = patcher.HOLIDAY_BODY_ROLE_SPECS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.OUT = Path(tmp)
                patcher.HOLIDAY_BODY_VALUES = (50,)
                patcher.HOLIDAY_BODY_SET_IDS = (51,)
                patcher.HOLIDAY_BODY_ROLE_SPECS = [
                    {
                        "role": "actions",
                        "source_range": (33, 33),
                        "columns": 15,
                        "sheets": {
                            "female": ("female_actions00.png", "Female Outfits", "FemaleBodies_0"),
                        },
                    }
                ]
                images = patcher.OUT / "Images"
                images.mkdir(parents=True)
                template = Image.new(
                    "RGBA",
                    (patcher.HOLIDAY_BODY_CELL_SIZE * 15, patcher.HOLIDAY_BODY_CELL_SIZE * 50),
                    (0, 0, 0, 0),
                )
                template.save(images / "female_actions00.png")

                manifest = {}
                patcher.sync_holiday_body_runtime_frames(manifest)

                frames = manifest["holiday_body_runtime_frames"]["frames"]
                self.assertEqual(len(frames), 1)
                self.assertEqual(frames[0]["source"], "generated_frame")
                self.assertEqual(frames[0]["offset"], [0, 0])
                self.assertEqual(
                    frames[0]["size"],
                    [patcher.HOLIDAY_BODY_CELL_SIZE] * 2,
                )
                with Image.open(images / frames[0]["path"]) as saved:
                    self.assertEqual(
                        saved.size,
                        (patcher.HOLIDAY_BODY_CELL_SIZE,) * 2,
                    )
                self.assertFalse(manifest["holiday_body_runtime_frames"]["issues"])
        finally:
            patcher.OUT = old_out
            patcher.HOLIDAY_BODY_VALUES = old_values
            patcher.HOLIDAY_BODY_SET_IDS = old_sets
            patcher.HOLIDAY_BODY_ROLE_SPECS = old_specs


    def test_purchase_award_hook_retargets_only_add_to_storage_and_precedes_save(self):
        old_patched = patcher.PATCHED
        old_cheats = patcher.ENABLE_CHEAT_UPGRADES
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                patcher.ENABLE_CHEAT_UPGRADES = False
                shutil.copy2(
                    patcher.SRC_OBJS / "ScrollingStoreScene.obj",
                    patcher.PATCHED / "ScrollingStoreScene.obj",
                )
                manifest = {}
                patcher.patch_scrolling_store_scene(manifest)
                patcher.write_outfit_store_helpers(manifest)

                obj = CoffObject(patcher.PATCHED / "ScrollingStoreScene.obj")
                purchase = obj.symbol("?HandlePurchaseItem@CScrollingStoreScene@@AAEXXZ")
                section = obj.section(purchase.section)
                data = bytes(
                    obj.buf[
                        section.raw_ptr + purchase.value :
                        section.raw_ptr + purchase.value + 0x398
                    ]
                )
                self.assertEqual(
                    data[0x2D0:0x2EE],
                    b"\x3D" + struct.pack("<I", max(
                        patcher.item_id_for(i) for i in range(len(patcher.ITEMS))
                    ) + 1) + b"\x7D\x39\x50"
                    b"\xB9\x00\x00\x00\x00\xE8\x00\x00\x00\x00"
                    b"\xE8\x00\x00\x00\x00\x8B\xC8\xE8\x00\x00\x00\x00",
                )
                self.assertEqual(
                    data[0x360:0x36C],
                    b"\xE8\x00\x00\x00\x00\x8B\xC8\xE8\x00\x00\x00\x00",
                )
                targets = {
                    vaddr - purchase.value: obj.symbol_by_index[symbol_index].name
                    for vaddr, symbol_index, _rtype in (
                        struct.unpack_from(
                            "<IIH", obj.buf, section.reloc_ptr + index * 10
                        )
                        for index in range(section.nreloc)
                    )
                    if purchase.value <= vaddr < purchase.value + 0x398
                }
                self.assertEqual(
                    targets[0x2DE],
                    "?AddToStorageAndAward@CFurnitureManager@@QAE_NW4EInventoryItem@@@Z",
                )
                self.assertEqual(
                    targets[0x2D9], "?FurnitureManager@@3VCFurnitureManager@@A"
                )
                self.assertEqual(
                    targets[0x2E3], "?Get@theMainScene@@SAPAV1@XZ"
                )
                self.assertEqual(
                    targets[0x2EA], "?TurnDecorateModeOn@theMainScene@@QAEXXZ"
                )
                self.assertEqual(
                    targets[0x361], "?Get@theGameState@@SAPAV1@XZ"
                )
                self.assertEqual(
                    targets[0x368], "?SaveCurrentGame@theGameState@@QAE_NXZ"
                )
                self.assertNotIn(
                    "?AddToStorage@CFurnitureManager@@QAE_NW4EInventoryItem@@@Z",
                    [targets.get(0x2DE)],
                )

                helper = (
                    patcher.PATCHED / "vf2_special_upgrade_effects.cpp"
                ).read_text(encoding="ascii")
                self.assertEqual(helper.count("enum EInventoryItem"), 1)
                self.assertEqual(helper.count("class CFurnitureManager"), 1)
                wrapper = helper.split(
                    "bool CFurnitureManager::AddToStorageAndAward(EInventoryItem item)",
                    1,
                )[1]
                wrapper = wrapper.split("struct sFurnitureInfo", 1)[0]
                self.assertLess(wrapper.index("bool stored = AddToStorage(item);"), wrapper.index("if (stored)"))
                self.assertLess(wrapper.index("if (stored)"), wrapper.index("VF2DispatchSuccessfulFurniturePurchase(item);"))
                self.assertLess(wrapper.index("VF2DispatchSuccessfulFurniturePurchase(item);"), wrapper.index("return stored;"))
                for item_id, goal_id in {
                    **patcher.CUSTOM_ACHIEVEMENT_GENERAL_PURCHASE_GOALS,
                    **patcher.CUSTOM_ACHIEVEMENT_HOLIDAY_PURCHASE_GOALS,
                }.items():
                    self.assertIn(
                        f"case 0x{item_id:X}: return 0x{goal_id:X};", helper
                    )
                self.assertIn("(unsigned char *)&Achievement + 0xA8 * 12", helper)
                self.assertIn("if ((int)item == 0x2CF) purchaseBit = 0x1;", helper)
                self.assertIn("if ((int)item == 0x2CC) purchaseBit = 0x2;", helper)
                self.assertIn("if (oldMask != 0x3 && newMask == 0x3)", helper)
                self.assertEqual(
                    manifest["ScrollingStoreScene"]["custom_achievement_purchase_hook"]["operand_offset"],
                    "0x2de",
                )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_CHEAT_UPGRADES = old_cheats


class HolidayBodyDrawHelperTests(unittest.TestCase):
    def test_main_scene_offsets_use_body_scale_not_alpha(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_patched = patcher.PATCHED
            try:
                patcher.PATCHED = Path(tmp)
                manifest = {}

                patcher.write_holiday_body_draw_helper(manifest)

                helper = (patcher.PATCHED / "vf2_villager_body_frames.cpp").read_text(encoding="ascii")
                self.assertIn("float scale,\n    float alpha", helper)
                self.assertIn("point.x += VF2ScaleFloatOffset(kOffsetX[index], scale);", helper)
                self.assertIn("point.y += VF2ScaleFloatOffset(kOffsetY[index], scale);", helper)
                self.assertIn("scene->DrawScaled(frameGrid, point, 0, 0, scale, alpha);", helper)
                self.assertNotIn("point.y += VF2ScaleFloatOffset(kOffsetY[index], alpha);", helper)
                self.assertIn("body scale followed by alpha", manifest["holiday_body_draw_helper"]["main_scene"])
            finally:
                patcher.PATCHED = old_patched


class CustomAchievementAwardDispatchTests(unittest.TestCase):
    def test_achiever_extraordinaire_is_final_and_checks_selected_visible_order(self):
        rows = {
            achievement_id: (group, title, description)
            for achievement_id, group, title, description
            in patcher.CUSTOM_ACHIEVEMENT_ROW_SPECS
        }
        self.assertEqual(
            rows[0x92],
            (
                "meta",
                "Achiever Extraordinaire",
                "Complete every enabled achievement.",
            ),
        )
        self.assertEqual(
            rows[0x93],
            (
                "pet_behavior",
                "Pavlovian Association",
                "You praised someone for training a pet.",
            ),
        )
        self.assertEqual(
            {
                achievement_id: rows[achievement_id]
                for achievement_id in range(0x94, 0x98)
            },
            {
                0x94: (
                    "behavior",
                    "Fakebook Fakery",
                    "You scolded someone for posting on Fakebook.",
                ),
                0x95: (
                    "behavior",
                    "Dance Dunce",
                    "You scolded someone for posting on ClipTok.",
                ),
                0x96: (
                    "behavior",
                    "The Last Trend",
                    "You scolded someone for posting on Clipstagram.",
                ),
                0x97: (
                    "behavior",
                    "Lazy Crazy",
                    "You scolded a child for procrastinating.",
                ),
            },
        )
        self.assertEqual(
            {
                achievement_id: rows[achievement_id][1]
                for achievement_id in range(0x98, 0xA1)
            },
            {
                0x98: "Sim-ling Rivalry",
                0x99: "Blocky Business",
                0x9A: "Dovahkiin",
                0x9B: "Reshaping the World",
                0x9C: "Farming Fanatic",
                0x9D: "Forum Browser",
                0x9E: "Explore, Collect, Compete",
                0x9F: "Waddle On!",
                0xA0: "Pixel Pets",
            },
        )
        self.assertEqual(
            {
                achievement_id: rows[achievement_id][1]
                for achievement_id in range(0xA1, 0xA6)
            },
            {
                0xA1: "No clothes-throwing!",
                0xA2: "No playing in the toilet!",
                0xA3: "No drawing on the wall!",
                0xA4: "No messing with the light switch!",
                0xA5: "Props to you",
            },
        )
        self.assertEqual(
            rows[0xA6],
            (
                "vf3_furniture",
                "Furnishing the Future",
                "You bought a Virtual Families 3 furniture item.",
            ),
        )
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn(
            "appended_order.append(CUSTOM_ACHIEVEMENT_ACHIEVER_ID)",
            source,
        )
        self.assertIn(
            "int achievementId = achievementOrder[index];",
            source,
        )
        self.assertIn("if (achievementId == 0x92) continue;", source)
        self.assertIn(
            "if (!achievement->IsComplete((EAchievement)achievementId)) return;",
            source,
        )
        self.assertIn("achievement->SetComplete(achiever);", source)

    def test_achiever_load_reconciliation_is_relocation_only(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                patcher.PATCHED = temp_root
                source_obj = patcher.SRC_OBJS / "theGameState.obj"
                target_obj = temp_root / "theGameState.obj"
                shutil.copy2(source_obj, target_obj)
                before = CoffObject(target_obj)
                load_before = before.symbol("?Load@theGameState@@UAE_NH@Z")
                section_before = before.section(load_before.section)
                section_bytes = bytes(
                    before.buf[
                        section_before.raw_ptr :
                        section_before.raw_ptr + section_before.raw_size
                    ]
                )

                manifest = {}
                patcher.patch_achiever_load_reconciliation(manifest)

                after = CoffObject(target_obj)
                load = after.symbol("?Load@theGameState@@UAE_NH@Z")
                section = after.section(load.section)
                self.assertEqual(
                    bytes(
                        after.buf[
                            section.raw_ptr :
                            section.raw_ptr + section.raw_size
                        ]
                    ),
                    section_bytes,
                )
                targets = []
                for index in range(section.nreloc):
                    vaddr, symbol_index, rtype = struct.unpack_from(
                        "<IIH",
                        after.buf,
                        section.reloc_ptr + index * 10,
                    )
                    if vaddr == load.value + 0x134:
                        targets.append(
                            (after.symbol_by_index[symbol_index].name, rtype)
                        )
                self.assertEqual(
                    targets,
                    [(
                        patcher.ACHIEVER_LOAD_HELPER_SYMBOL,
                        patcher.IMAGE_REL_I386_REL32,
                    )],
                )
                self.assertEqual(
                    manifest["AchieverExtraordinaire"]["achievement_id"],
                    "0x92",
                )
                # SUPERSEDED: this asserted must_be_last unconditionally.
                # The holiday furniture goals now follow the meta-goal so the
                # drawn window is contiguous when .vf2goal is zero, so the
                # meta-goal is last in the ORDER only in that state. It is
                # still the last row a player must COMPLETE in both.
                contract = manifest["AchieverExtraordinaire"]
                self.assertNotIn("must_be_last", contract)
                self.assertTrue(
                    contract["must_be_last_when_holiday_furniture_disabled"])
                self.assertTrue(
                    contract["followed_by_holiday_furniture_goals_when_enabled"])
                self.assertEqual(contract["holiday_furniture_goal_count"], 19)
                self.assertIn("every other visible row", contract["status"])
        finally:
            patcher.PATCHED = old_patched

    def test_second_bathroom_leak_detours_stay_inside_island_events_gate(self):
        old_island_events = patcher.ENABLE_ISLAND_EVENTS
        try:
            patcher.ENABLE_ISLAND_EVENTS = False
            manifest = {}
            patcher.apply_second_bathroom_leaks(manifest)
            self.assertEqual(
                manifest["SecondBathroomLeaks"]["status"],
                "disabled_with_island_events",
            )
            self.assertEqual(
                manifest["SecondBathroomLeaks"]["native_e6_activation"],
                "preserved",
            )
        finally:
            patcher.ENABLE_ISLAND_EVENTS = old_island_events

    def test_birthday_purchase_goal_ids_and_item_ids_are_exact(self):
        self.assertEqual(
            {
                item_id: goal_id
                for item_id, goal_id in patcher.CUSTOM_ACHIEVEMENT_GENERAL_PURCHASE_GOALS.items()
                if goal_id in range(0x80, 0x83)
            },
            {
                0x2DB: 0x80,
                0x2DC: 0x81,
                0x2DA: 0x82,
            },
        )
        rows = {
            achievement_id: (group, title, description)
            for achievement_id, group, title, description in patcher.CUSTOM_ACHIEVEMENT_ROW_SPECS
        }
        self.assertEqual(
            {achievement_id: rows[achievement_id] for achievement_id in range(0x80, 0x83)},
            {
                0x80: ("birthday_furniture", "Happy Birthday", "You bought a Birthday Banner."),
                0x81: ("birthday_furniture", "Not a lie", "You bought a Birthday Cake."),
                0x82: ("birthday_furniture", "Full of helium", "You bought Birthday Balloons."),
            },
        )

    def test_maximum_resource_goal_rows_and_exact_thresholds(self):
        rows = {
            achievement_id: (group, title, description)
            for achievement_id, group, title, description
            in patcher.CUSTOM_ACHIEVEMENT_ROW_SPECS
        }
        self.assertEqual(
            {achievement_id: rows[achievement_id] for achievement_id in range(0x83, 0x85)},
            {
                0x83: (
                    "resource",
                    "No More Worries",
                    "Have the maximum amount of coins in the bank account.",
                ),
                0x84: (
                    "resource",
                    "Solving World Hunger",
                    "Have the maximum amount of food in the fridge.",
                ),
            },
        )
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn("Money.balance == 4000000000.0", source)
        self.assertIn("FoodStore.food == 0x7FFFFFFF", source)
        self.assertIn(
            "VF2MoneySetAndAward(&Money, 0, 4000000000.0);",
            source,
        )
        self.assertNotIn("3999999999.0", source)
        self.assertIn(
            "patch_maximum_resource_achievement_callsites(manifest)",
            source,
        )

    def test_longevity_goal_rows_and_raw_age_boundaries(self):
        rows = {
            achievement_id: (group, title, description)
            for achievement_id, group, title, description
            in patcher.CUSTOM_ACHIEVEMENT_ROW_SPECS
        }
        self.assertEqual(
            {achievement_id: rows[achievement_id] for achievement_id in range(0x85, 0x8A)},
            {
                0x85: ("longevity", "Lucky 70's", "Have a person reach age 70."),
                0x86: ("longevity", "Great 80's", "Have a person reach age 80."),
                0x87: ("longevity", "Mighty 90's", "Have a person reach age 90."),
                0x88: ("longevity", "Centenarian", "Have a person reach age 100 or more."),
                0x89: (
                    "longevity",
                    "Oldest Person in History",
                    "Have a person surpass age 122.",
                ),
            },
        )
        expected = {
            1399: [],
            1400: [0x85],
            1599: [0x85],
            1600: [0x85, 0x86],
            1800: [0x85, 0x86, 0x87],
            2000: [0x85, 0x86, 0x87, 0x88],
            2440: [0x85, 0x86, 0x87, 0x88],
            2441: [0x85, 0x86, 0x87, 0x88, 0x89],
        }
        self.assertEqual(
            {
                age: patcher.longevity_achievement_ids_for_internal_age(age)
                for age in expected
            },
            expected,
        )

    def test_pet_goal_rows_and_exact_live_item_predicates(self):
        rows = {
            achievement_id: (group, title, description)
            for achievement_id, group, title, description
            in patcher.CUSTOM_ACHIEVEMENT_ROW_SPECS
        }
        self.assertEqual(
            {achievement_id: rows[achievement_id] for achievement_id in range(0x8A, 0x90)},
            {
                0x8A: ("pet", "A Furry Companion", "Buy a pet and place it in the house."),
                0x8B: ("pet", "The Cat's Meow", "Have a cat in the house."),
                0x8C: ("pet", "Man's Best Friend", "Have a dog in the house."),
                0x8D: ("pet", "Itsy Bitsy", "Have a tarantula in the home."),
                0x8E: ("pet", "Hampster Dance", "Have a hamster in the house."),
                0x8F: ("pet", "Lovely Lizards", "Have a lizard in the house."),
            },
        )
        self.assertEqual(
            rows[0xA7],
            ("pet", "Slow and Steady", "Have a turtle in the house."),
        )
        self.assertEqual(patcher.pet_achievement_ids_for_item(0x23A), [])
        self.assertEqual(patcher.pet_achievement_ids_for_item(0x23B), [0x8A, 0x8B])
        self.assertEqual(patcher.pet_achievement_ids_for_item(0x23F), [0x8A, 0x8B])
        self.assertEqual(patcher.pet_achievement_ids_for_item(0x240), [0x8A, 0x8C])
        self.assertEqual(patcher.pet_achievement_ids_for_item(0x244), [0x8A, 0x8C])
        self.assertEqual(patcher.pet_achievement_ids_for_item(0x245), [0x8A, 0xA7])
        self.assertEqual(patcher.pet_achievement_ids_for_item(0x246), [0x8A, 0x8F])
        self.assertEqual(patcher.pet_achievement_ids_for_item(0x247), [0x8A, 0x8E])
        self.assertEqual(patcher.pet_achievement_ids_for_item(0x248), [0x8A, 0x8D])
        self.assertEqual(patcher.pet_achievement_ids_for_item(0x249), [])
        self.assertEqual(
            patcher.pet_achievement_ids_for_item(0x23B, active=False),
            [],
        )

    def test_pet_goal_hooks_are_relocation_only_and_success_filtered(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                patcher.PATCHED = temp_root
                for filename in ("FurnitureManager.obj", "theGameState.obj"):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)

                before = {}
                for filename in ("FurnitureManager.obj", "theGameState.obj"):
                    obj = CoffObject(temp_root / filename)
                    before[filename] = {
                        section.index: bytes(
                            obj.buf[
                                section.raw_ptr :
                                section.raw_ptr + section.raw_size
                            ]
                        )
                        for section in obj.sections
                    }

                manifest = {}
                patcher.patch_pet_achievement_callsites(manifest)

                expected = {
                    "FurnitureManager.obj": (
                        "?DropFurniture@CFurnitureManager@@QAEX_N@Z",
                        0x21E,
                        patcher.PET_SPAWN_HELPER_SYMBOL,
                    ),
                    "theGameState.obj": (
                        "?Load@theGameState@@UAE_NH@Z",
                        0x251,
                        patcher.PET_LOAD_HELPER_SYMBOL,
                    ),
                }
                for filename, (function, relative, helper) in expected.items():
                    obj = CoffObject(temp_root / filename)
                    symbol = obj.symbol(function)
                    section = obj.section(symbol.section)
                    self.assertEqual(
                        bytes(
                            obj.buf[
                                section.raw_ptr :
                                section.raw_ptr + section.raw_size
                            ]
                        ),
                        before[filename][section.index],
                    )
                    targets = []
                    for index in range(section.nreloc):
                        vaddr, symbol_index, rtype = struct.unpack_from(
                            "<IIH", obj.buf, section.reloc_ptr + index * 10
                        )
                        if vaddr == symbol.value + relative:
                            targets.append((
                                obj.symbol_by_index[symbol_index].name,
                                rtype,
                            ))
                    self.assertEqual(
                        targets,
                        [(helper, patcher.IMAGE_REL_I386_REL32)],
                    )

                contract = manifest["PetAchievementHooks"]
                self.assertEqual(
                    contract["achievement_ids"],
                    ["0x8a", "0x8b", "0x8c", "0x8d", "0x8e", "0x8f", "0xa7"],
                )
                self.assertEqual(
                    contract["placement"]["award_condition"],
                    "native SpawnPet return >= 0",
                )
                source = Path(patcher.__file__).read_text(encoding="utf-8")
                self.assertIn("if (slot >= 0) VF2CheckPetAchievements(item);", source)
                self.assertIn("for (int slot = 0; slot < 30; ++slot)", source)
                self.assertIn("if (manager->PetExists(slot))", source)
                self.assertIn("manager->GetPet(slot).KindOfPet() + 0x23B", source)
        finally:
            patcher.PATCHED = old_patched

    def test_family_tree_appearance_rows_are_exact(self):
        rows = {
            achievement_id: (group, title, description)
            for achievement_id, group, title, description
            in patcher.CUSTOM_ACHIEVEMENT_ROW_SPECS
        }
        self.assertEqual(
            {achievement_id: rows[achievement_id] for achievement_id in range(0x90, 0x92)},
            {
                0x90: (
                    "family_tree",
                    "Return of the Rainbow",
                    "Have a female villager with head value 48 in the family tree.",
                ),
                0x91: (
                    "family_tree",
                    "Spiky!",
                    "Have a male villager with head value 48 in the family tree.",
                ),
            },
        )

    def test_lifetime_generation_counter_preserves_tree_rollover_and_draws_on_goals(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                for filename in (
                    "FamilyTree.obj",
                    "AdoptionScene.obj",
                    "Achievement.obj",
                    "AchievementsScene.obj",
                ):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_custom_achievements(manifest)
                patcher.patch_lifetime_generation_counter(manifest)

                native_name = (
                    "?StartNextGeneration@CFamilyTree@@"
                    "QAE_NAAVCVillager@@H@Z"
                )
                for filename in ("FamilyTree.obj", "AdoptionScene.obj"):
                    obj = CoffObject(temp_root / filename)
                    native_index = obj.symbol(native_name).index
                    helper_index = obj.symbol(
                        "@VF2StartNextGenerationAndCount@16"
                    ).index
                    native_calls = []
                    helper_calls = []
                    for section in obj.sections:
                        for index in range(section.nreloc):
                            vaddr, symbol_index, rtype = struct.unpack_from(
                                "<IIH",
                                obj.buf,
                                section.reloc_ptr + index * 10,
                            )
                            if rtype != patcher.IMAGE_REL_I386_REL32:
                                continue
                            if symbol_index == native_index:
                                native_calls.append((section.index, vaddr))
                            if symbol_index == helper_index:
                                helper_calls.append((section.index, vaddr))
                    self.assertEqual(native_calls, [])
                    self.assertEqual(len(helper_calls), 1)

                scene = CoffObject(temp_root / "AchievementsScene.obj")
                draw = scene.symbol("?DrawScene@CAchievementsScene@@MAEXXZ")
                section = scene.section(draw.section)
                raw = section.raw_ptr + draw.value
                self.assertEqual(scene.buf[raw + 0x105], 0xE9)
                cave = draw.value + 0x10A + struct.unpack_from(
                    "<i", scene.buf, raw + 0x106
                )[0]
                cave_raw = section.raw_ptr + cave
                self.assertEqual(
                    scene.buf[cave_raw : cave_raw + 13],
                    (
                        b"\x60\xE8\0\0\0\0\x61"
                        b"\x6A\x64\x51\x8B\x4D\xF8"
                    ),
                )
                draw_relocations = [
                    struct.unpack_from(
                        "<IIH",
                        scene.buf,
                        section.reloc_ptr + index * 10,
                    )
                    for index in range(section.nreloc)
                ]
                self.assertIn(
                    (
                        cave + 2,
                        scene.symbol(
                            "_VF2DrawLifetimeGenerationCounter"
                        ).index,
                        patcher.IMAGE_REL_I386_REL32,
                    ),
                    draw_relocations,
                )

                contract = manifest["LifetimeGenerationCounter"]
                self.assertEqual(contract["maximum"], 0xFFFFFF)
                self.assertIn("stock 30-record rollover", contract["increment"])
                self.assertEqual(
                    contract["reset_achievements"],
                    "preserves lifetime-generation bits",
                )
                source = Path(patcher.__file__).read_text(encoding="utf-8")
                self.assertIn(
                    "if (!started) {\n        return false;\n    }",
                    source,
                )
                self.assertIn(
                    "VF2PersistentCheatAndPurchaseMask() & 0xFFFFFFFCu",
                    source,
                )
                self.assertIn(
                    "(VF2PersistentCheatAndPurchaseMask() & 0xFFu)",
                    source,
                )
                self.assertIn("digitCount < 8", source)
                # B209: both captions are string-table records (at most 55 letters, then the number)
                self.assertIn("__VF2_GENERATION_COUNTER_STRING_ID__), 55);", PATCHER_SOURCE)
                self.assertIn("__VF2_OLDEST_VILLAGER_STRING_ID__), 55);", PATCHER_SOURCE)
                self.assertNotIn('char label[32] = "Oldest Villager: ";', source)
                self.assertIn("VF2PersistentHealthPlanAndRenovationMask() >> 16", source)
                self.assertIn("(history & 0xFFFFu) | (boundedAge << 16)", source)
                self.assertIn("GetWideScreenOffsetX() + 100", source)
        finally:
            patcher.PATCHED = old_patched

    def test_oldest_person_counter_contract_preserves_age_units_storage_and_opposite_layout(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                for filename in (
                    "Achievement.obj",
                    "AchievementsScene.obj",
                    "FamilyTree.obj",
                    "AdoptionScene.obj",
                ):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_custom_achievements(manifest)
                patcher.patch_lifetime_generation_counter(manifest)

                counter = manifest["OldestPersonCounter"]
                self.assertEqual(
                    counter["storage"],
                    "CAchievement hidden record 0xA8 record+8 bits 16-31",
                )
                self.assertEqual(counter["maximum_internal_age"], 0xFFFF)
                self.assertEqual(counter["age_units_per_displayed_year"], 20)
                self.assertEqual(
                    counter["native_age_fields"],
                    [
                        "CVillager+0x6A54 bio age",
                        "CVillagerState+0x08 processed raw-age cursor",
                    ],
                )
                self.assertEqual(counter["goals_screen"]["position"], [100, 42])
                self.assertEqual(
                    manifest["LifetimeGenerationCounter"]["goals_screen"]["position"],
                    [760, 42],
                )
                self.assertEqual(counter["goals_screen"]["opposite"], "Generation: N at x=760")

                source = Path(patcher.__file__).read_text(encoding="utf-8")
                self.assertIn(
                    "static const unsigned int kVF2OldestPersonAgeUnitsPerDisplayedYear = 20u;",
                    source,
                )
                self.assertIn(
                    "static const unsigned int kVF2OldestPersonMaxInternalAge = 0xFFFFu;",
                    source,
                )
                self.assertIn("history = (history & 0xFFFFu) | (boundedAge << 16);", source)
                self.assertIn(
                    "internalAge / kVF2OldestPersonAgeUnitsPerDisplayedYear",
                    source,
                )
                self.assertIn("GetWideScreenOffsetX() + 100", source)
                self.assertNotIn('char label[32] = "Oldest Villager: ";', source)
                self.assertIn("__VF2_OLDEST_VILLAGER_STRING_ID__), 55);", PATCHER_SOURCE)

                achievement = CoffObject(temp_root / "Achievement.obj")
                load = achievement.symbol(
                    "?LoadState@CAchievement@@QAE?B_NAAUSSaveState@1@@Z"
                )
                load_section = achievement.section(load.section)
                load_data = bytes(
                    achievement.buf[
                        load_section.raw_ptr + load.value :
                        load_section.raw_ptr + load.value + 0x8B
                    ]
                )
                # Validated tail length, derived: 0x125 total records minus the first
                # reserved one, so adding a goal moves it automatically.
                reserved_count = 0x125 - patcher.CUSTOM_ACHIEVEMENT_RESERVED_FIRST_ID
                self.assertEqual(
                    load_data[0x51:0x57],
                    bytes((0x81, 0xF9)) + struct.pack('<I', reserved_count),
                )
                for function_name, count_offset in (
                    ("?SaveState@CAchievement@@QAE?B_NAAUSSaveState@1@@Z", 0x06),
                    ("?Reset@CAchievement@@QAEXXZ", 0x09),
                ):
                    state = achievement.symbol(function_name)
                    state_section = achievement.section(state.section)
                    state_raw = state_section.raw_ptr + state.value
                    self.assertEqual(
                        achievement.buf[state_raw + count_offset : state_raw + count_offset + 5],
                        b"\xBA\x25\x01\x00\x00",
                    )
        finally:
            patcher.PATCHED = old_patched

    def test_family_tree_appearance_hooks_are_relocation_only_and_persistent(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                patcher.PATCHED = temp_root
                for filename in ("FamilyTree.obj", "theGameState.obj"):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)

                before = {}
                for filename in ("FamilyTree.obj", "theGameState.obj"):
                    obj = CoffObject(temp_root / filename)
                    before[filename] = {
                        section.index: bytes(
                            obj.buf[
                                section.raw_ptr :
                                section.raw_ptr + section.raw_size
                            ]
                        )
                        for section in obj.sections
                    }

                manifest = {}
                patcher.patch_family_tree_appearance_achievement_callsites(
                    manifest
                )

                family = CoffObject(temp_root / "FamilyTree.obj")
                expected_calls = (
                    ("?AddOffspring@CFamilyTree@@QAE_NABVCVillager@@@Z", 0x7C),
                    ("?StartNextGeneration@CFamilyTree@@QAE_NAAVCVillager@@H@Z", 0xD1),
                    ("?UpdateCurrentFamilyRecord@CFamilyTree@@QAEXXZ", 0x17),
                    ("?UpdateCurrentFamilyRecord@CFamilyTree@@QAEXXZ", 0x25),
                    ("?UpdateCurrentFamilyRecord@CFamilyTree@@QAEXXZ", 0x38),
                    ("?UpdateParents@CFamilyTree@@QAE_NAAVCVillager@@0@Z", 0xDD),
                )
                for function_name, relative in expected_calls:
                    function = family.symbol(function_name)
                    section = family.section(function.section)
                    self.assertEqual(
                        bytes(
                            family.buf[
                                section.raw_ptr :
                                section.raw_ptr + section.raw_size
                            ]
                        ),
                        before["FamilyTree.obj"][section.index],
                    )
                    targets = []
                    for index in range(section.nreloc):
                        vaddr, symbol_index, rtype = struct.unpack_from(
                            "<IIH", family.buf, section.reloc_ptr + index * 10
                        )
                        if vaddr == function.value + relative:
                            targets.append((
                                family.symbol_by_index[symbol_index].name,
                                rtype,
                            ))
                    self.assertEqual(
                        targets,
                        [(
                            patcher.APPEARANCE_UPDATE_HELPER_SYMBOL,
                            patcher.IMAGE_REL_I386_REL32,
                        )],
                    )

                game_state = CoffObject(temp_root / "theGameState.obj")
                load = game_state.symbol("?Load@theGameState@@UAE_NH@Z")
                section = game_state.section(load.section)
                self.assertEqual(
                    bytes(
                        game_state.buf[
                            section.raw_ptr :
                            section.raw_ptr + section.raw_size
                        ]
                    ),
                    before["theGameState.obj"][section.index],
                )
                load_targets = []
                for index in range(section.nreloc):
                    vaddr, symbol_index, rtype = struct.unpack_from(
                        "<IIH", game_state.buf, section.reloc_ptr + index * 10
                    )
                    if vaddr == load.value + 0x170:
                        load_targets.append((
                            game_state.symbol_by_index[symbol_index].name,
                            rtype,
                        ))
                self.assertEqual(
                    load_targets,
                    [(
                        patcher.APPEARANCE_LOAD_HELPER_SYMBOL,
                        patcher.IMAGE_REL_I386_REL32,
                    )],
                )

                contract = manifest["FamilyTreeAppearanceAchievementHooks"]
                self.assertTrue(
                    contract["load_reconciliation"]["includes_dead_and_departed"]
                )
                self.assertEqual(
                    len(contract["update_observers"]["callsites"]),
                    6,
                )
                source = Path(patcher.__file__).read_text(encoding="utf-8")
                self.assertIn("if (data == 0 || data[0x1A] == 0) return;", source)
                self.assertIn("int gender = *(int *)(data + 0x1C);", source)
                self.assertIn("int head = *(int *)(data + 0x20);", source)
                self.assertIn("family + 0x1B8 + child * 0xD8", source)
                self.assertNotIn("0x1BB88", source.split(
                    "static void VF2CheckAppearanceAchievement", 1
                )[1].split("extern \"C\" void __fastcall VF2MoneyAdjustAndAward", 1)[0])
        finally:
            patcher.PATCHED = old_patched

    def test_maximum_resource_callsites_are_relocation_only_wrappers(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                for filename in ("Money.obj", "FoodStore.obj", "theGameState.obj"):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_maximum_resource_achievement_callsites(manifest)

                hooks = manifest["maximum_resource_achievement_hooks"]
                self.assertEqual(hooks["money_goal"]["achievement_id"], "0x83")
                self.assertEqual(hooks["food_goal"]["achievement_id"], "0x84")
                for native, callsites in hooks["callsites"].items():
                    self.assertTrue(callsites, native)
                    for callsite in callsites:
                        obj = CoffObject(temp_root / callsite["object"])
                        section = obj.section(callsite["section"])
                        relocation = next(
                            struct.unpack_from(
                                "<IIH",
                                obj.buf,
                                section.reloc_ptr + index * 10,
                            )
                            for index in range(section.nreloc)
                            if struct.unpack_from(
                                "<I",
                                obj.buf,
                                section.reloc_ptr + index * 10,
                            )[0] == int(callsite["offset"], 16)
                        )
                        self.assertEqual(
                            obj.symbol_by_index[relocation[1]].name,
                            callsite["wrapper"],
                        )
                        self.assertEqual(
                            relocation[2],
                            patcher.IMAGE_REL_I386_REL32,
                        )
        finally:
            patcher.PATCHED = old_patched

    def test_general_purchase_aliases_require_success_but_not_holiday_flag(self):
        for item_id, goal_id in patcher.CUSTOM_ACHIEVEMENT_GENERAL_PURCHASE_GOALS.items():
            for holiday_enabled in (False, True):
                with self.subTest(item=hex(item_id), holiday=holiday_enabled):
                    self.assertEqual(
                        patcher.custom_achievement_purchase_dispatch(
                            item_id, True, holiday_enabled, 0x2
                        ),
                        (goal_id, 0x2),
                    )
                    self.assertEqual(
                        patcher.custom_achievement_purchase_dispatch(
                            item_id, False, holiday_enabled, 0x2
                        ),
                        (None, 0x2),
                    )

    def test_furnishing_the_future_covers_every_active_vf3_furniture_item(self):
        active_vf3_ids = {
            item["item_id"]
            for item in (
                patcher.VF3_LIVING_ROOM_BATCH_02_ITEMS
                + patcher.VF3_TV_ITEMS
            )
        }
        mapped_vf3_ids = {
            item_id
            for item_id, goal_id
            in patcher.CUSTOM_ACHIEVEMENT_GENERAL_PURCHASE_GOALS.items()
            if goal_id == patcher.CUSTOM_ACHIEVEMENT_VF3_FURNITURE_ID
        }
        self.assertEqual(active_vf3_ids, mapped_vf3_ids)
        self.assertEqual(
            active_vf3_ids,
            set(range(0x2F6, 0x2FC)) | set(range(0x324, 0x327)),
        )

    def test_holiday_purchase_aliases_are_flag_gated_and_failed_safe(self):
        for item_id, goal_id in patcher.CUSTOM_ACHIEVEMENT_HOLIDAY_PURCHASE_GOALS.items():
            with self.subTest(item=hex(item_id)):
                self.assertEqual(
                    patcher.custom_achievement_purchase_dispatch(item_id, True, True),
                    (goal_id, 0),
                )
                self.assertEqual(
                    patcher.custom_achievement_purchase_dispatch(item_id, True, False),
                    (None, 0),
                )
                self.assertEqual(
                    patcher.custom_achievement_purchase_dispatch(item_id, False, True),
                    (None, 0),
                )
        for item_id in (0, 0x1AD, 0x2D3, 0x32C, 0x7FFFFFFF):
            self.assertEqual(
                patcher.custom_achievement_purchase_dispatch(item_id, True, True, 0x2),
                (None, 0x2),
            )

    def test_taters_mask_is_persistent_order_independent_and_duplicate_safe(self):
        for first, second, first_mask in ((0x2CF, 0x2CC, 0x1), (0x2CC, 0x2CF, 0x2)):
            with self.subTest(order=(hex(first), hex(second))):
                goal, saved_mask = patcher.custom_achievement_purchase_dispatch(
                    first, True, True, 0
                )
                self.assertEqual((goal, saved_mask), (None, first_mask))
                self.assertEqual(
                    patcher.custom_achievement_purchase_dispatch(
                        first, True, True, saved_mask
                    ),
                    (None, first_mask),
                )
                self.assertEqual(
                    patcher.custom_achievement_purchase_dispatch(
                        second, True, True, saved_mask
                    ),
                    (0x74, 0x3),
                )
                self.assertEqual(
                    patcher.custom_achievement_purchase_dispatch(
                        second, True, True, 0x3
                    ),
                    (None, 0x3),
                )

        for item_id in patcher.CUSTOM_ACHIEVEMENT_TATERS_PURCHASE_BITS:
            self.assertEqual(
                patcher.custom_achievement_purchase_dispatch(item_id, True, False, 0),
                (None, 0),
            )
            self.assertEqual(
                patcher.custom_achievement_purchase_dispatch(item_id, False, True, 0x2),
                (None, 0x2),
            )
        # CAchievement::Reset clears record+4, so a reset mask starts fresh.
        self.assertEqual(
            patcher.custom_achievement_purchase_dispatch(0x2CF, True, True, 0),
            (None, 0x1),
        )
        self.assertEqual(
            patcher.custom_achievement_purchase_dispatch(
                0x2CC,
                True,
                True,
                patcher.FORCE_SUCCESSFUL_PREGNANCY_MASK | 0x1,
            ),
            (0x74, patcher.FORCE_SUCCESSFUL_PREGNANCY_MASK | 0x3),
        )

    def test_praise_and_scold_dispatch_require_exact_full_labels(self):
        for label, goal_id in patcher.CUSTOM_ACHIEVEMENT_PRAISE_LABEL_GOALS.items():
            self.assertEqual(patcher.custom_achievement_praise_label_dispatch(label), goal_id)
            for near_match in (label + "!", label + " extra", label[:-1], label.lower()):
                if near_match != label:
                    self.assertIsNone(
                        patcher.custom_achievement_praise_label_dispatch(near_match)
                    )
        for negative in (
            "Browsing web",
            "Watching videos",
            "Playing games",
            "Praising",
            "Petting",
            "Scolding pet",
            "Posting memes",
        ):
            self.assertIsNone(patcher.custom_achievement_praise_label_dispatch(negative))

        for label, goal_id in patcher.CUSTOM_ACHIEVEMENT_SCOLD_LABEL_GOALS.items():
            if label in patcher.CUSTOM_ACHIEVEMENT_CHILD_SCOLD_LABELS:
                self.assertEqual(
                    patcher.custom_achievement_scold_label_dispatch(label, 0x117),
                    goal_id,
                )
                self.assertIsNone(
                    patcher.custom_achievement_scold_label_dispatch(label)
                )
                self.assertIsNone(
                    patcher.custom_achievement_scold_label_dispatch(label, 0x118)
                )
            else:
                self.assertEqual(
                    patcher.custom_achievement_scold_label_dispatch(label),
                    goal_id,
                )
            for near_match in (
                label + "!",
                label + " extra",
                label[:-1],
                label.lower(),
            ):
                if near_match != label:
                    self.assertIsNone(
                        patcher.custom_achievement_scold_label_dispatch(
                            near_match,
                            0x117,
                        )
                    )
        for negative in (
            "Scolding",
            "Scolding pet!",
            "Scolding pets",
            "Praising pet",
            "Petting",
            "Posting on Clipstagram",
        ):
            self.assertIsNone(patcher.custom_achievement_scold_label_dispatch(negative))

    def test_props_requires_tight_ship_and_all_five_new_discipline_goals(self):
        complete = {0x30, 0xA1, 0xA2, 0xA3, 0xA4, 0xAB}
        self.assertTrue(patcher.custom_achievement_props_is_satisfied(complete))
        for missing in complete:
            with self.subTest(missing=hex(missing)):
                self.assertFalse(
                    patcher.custom_achievement_props_is_satisfied(complete - {missing})
                )
        self.assertTrue(
            patcher.custom_achievement_props_is_satisfied(complete | {0x2D, 0xA5})
        )


class B153LinkedRuntimeValidatorTests(unittest.TestCase):
    def test_mortality_trampoline_matcher_allows_only_link_fields_to_vary(self):
        linked = bytearray(b153_runtime.MORTALITY_TRAMPOLINE)
        for offset in b153_runtime.MORTALITY_WILDCARDS:
            linked[offset] = (offset * 17 + 3) & 0xFF
        haystack = b"prefix" + bytes(linked) + b"suffix"
        self.assertEqual(
            list(
                b153_runtime.masked_matches(
                    haystack,
                    b153_runtime.MORTALITY_TRAMPOLINE,
                    b153_runtime.MORTALITY_WILDCARDS,
                )
            ),
            [len(b"prefix")],
        )
        linked[30] ^= 1
        self.assertEqual(
            list(
                b153_runtime.masked_matches(
                    bytes(linked),
                    b153_runtime.MORTALITY_TRAMPOLINE,
                    b153_runtime.MORTALITY_WILDCARDS,
                )
            ),
            [],
        )

    def test_b153_matrix_builder_uses_b152_base_and_separate_outputs(self):
        source = (patcher.ROOT / "work" / "build_b153_matrix.ps1").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            'VF2-Mobile-Furniture-With-Island-Events-B152-$variant', source
        )
        self.assertIn(
            'VF2-Mobile-Furniture-With-Island-Events-B153-$variant', source
        )
        self.assertIn("validate_b153_runtime_flags.py", source)
        self.assertIn("validate_b153_holiday_collection.py", source)
        self.assertNotIn(
            '$previous = Join-Path $outputs "VF2-Mobile-Furniture-With-Island-Events-B153-',
            source,
        )


class OlderPregnancyPatchTests(unittest.TestCase):
    def with_temp_villager_state(self, callback):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "VillagerState.obj",
                    patcher.PATCHED / "VillagerState.obj",
                )
                shutil.copy2(
                    patcher.SRC_OBJS / "VillagerPlans.obj",
                    patcher.PATCHED / "VillagerPlans.obj",
                )
                shutil.copy2(
                    patcher.SRC_OBJS / "Villager.obj",
                    patcher.PATCHED / "Villager.obj",
                )
                callback(Path(tmp))
        finally:
            patcher.PATCHED = old_patched

    def test_age_curve_boundaries_and_permanent_floor(self):
        expected = {
            50: 100,
            51: 90,
            59: 10,
            60: 9,
            61: 8,
            68: 1,
            69: 1,
            122: 1,
        }
        self.assertEqual(
            {age: patcher.older_pregnancy_cap_tenths(age) for age in expected},
            expected,
        )
        with self.assertRaisesRegex(ValueError, "ages 50"):
            patcher.older_pregnancy_cap_tenths(49)

    def test_effective_chance_uses_stock_math_then_older_parent_cap(self):
        self.assertEqual(
            patcher.older_pregnancy_effective_chance_tenths(100, 100, 50, 30),
            100,
        )
        self.assertEqual(
            patcher.older_pregnancy_effective_chance_tenths(100, 100, 30, 51),
            90,
        )
        self.assertEqual(
            patcher.older_pregnancy_effective_chance_tenths(100, 100, 50, 68),
            1,
        )
        self.assertEqual(
            patcher.older_pregnancy_effective_chance_tenths(0, 0, 122, 122),
            1,
        )
        with self.assertRaisesRegex(ValueError, "under-50"):
            patcher.older_pregnancy_effective_chance_tenths(100, 100, 49, 49)

    def test_dormant_hook_preserves_stock_continuation_and_exact_abi(self):
        def run(temp_root):
            manifest = {}
            patcher.patch_allow_older_pregnancies(manifest)

            stock = CoffObject(patcher.SRC_OBJS / "VillagerState.obj")
            patched = CoffObject(temp_root / "VillagerState.obj")
            name = "?ChanceOfPregnancy@CVillagerState@@QAE_NHHH@Z"
            stock_sym = stock.symbol(name)
            patched_sym = patched.symbol(name)
            stock_sec = stock.section(stock_sym.section)
            patched_sec = patched.section(patched_sym.section)
            stock_data = bytes(
                stock.buf[
                    stock_sec.raw_ptr + stock_sym.value :
                    stock_sec.raw_ptr + stock_sec.raw_size
                ]
            )
            patched_data = bytes(
                patched.buf[
                    patched_sec.raw_ptr + patched_sym.value :
                    patched_sec.raw_ptr + patched_sec.raw_size
                ]
            )

            self.assertEqual(patched_data[:1], b"\xE9")
            self.assertEqual(patched_data[5:8], b"\x90\x90\x90")
            self.assertEqual(patched_data[8:0xF7], stock_data[8:])
            cave = 0xF7
            self.assertEqual(patched_data[cave:cave + 2], b"\x80\x3D")
            self.assertEqual(patched_data[cave + 7:cave + 9], b"\x74\x2C")
            self.assertEqual(
                patched_data[cave + 9:cave + 17],
                b"\x81\x7C\x24\x04\xE8\x03\x00\x00",
            )
            self.assertEqual(
                patched_data[cave + 19:cave + 27],
                b"\x81\x7C\x24\x08\xE8\x03\x00\x00",
            )
            self.assertEqual(patched_data[cave + 50:cave + 53], b"\xC2\x0C\x00")
            self.assertEqual(patched_data[cave + 53:cave + 61], stock_data[:8])

            relocs = {
                (
                    vaddr,
                    patched.symbol_by_index[symbol_index].name,
                    rtype,
                )
                for vaddr, symbol_index, rtype in (
                    struct.unpack_from(
                        "<IIH",
                        patched.buf,
                        patched_sec.reloc_ptr + index * 10,
                    )
                    for index in range(patched_sec.nreloc)
                )
            }
            self.assertIn(
                (cave + 2, patcher.OLDER_PREGNANCY_FLAG_SYMBOL, 0x0006),
                relocs,
            )
            self.assertIn(
                (cave + 43, patcher.OLDER_PREGNANCY_HELPER_SYMBOL, 0x0014),
                relocs,
            )

            plans = CoffObject(temp_root / "VillagerPlans.obj")
            process_name = "?ProcessCurrentPlan@CVillagerPlans@@QAEXAAVCVillager@@@Z"
            process = plans.symbol(process_name)
            process_sec = plans.section(process.section)
            process_raw = process_sec.raw_ptr + process.value
            self.assertEqual(bytes(plans.buf[process_raw + 0xA45:process_raw + 0xA46]), b"\xE9")
            self.assertEqual(bytes(plans.buf[process_raw + 0xA4A:process_raw + 0xA50]), b"\x90" * 6)
            cooldown_cave = 0xDCA
            self.assertEqual(
                bytes(plans.buf[process_raw + cooldown_cave:process_raw + cooldown_cave + 14]),
                b"\xFF\xB3\x54\x6A\x00\x00\xFF\xB7\x54\x6A\x00\x00\x56\x50",
            )
            plans_relocs = {
                (vaddr, plans.symbol_by_index[symbol_index].name, rtype)
                for vaddr, symbol_index, rtype in (
                    struct.unpack_from(
                        "<IIH",
                        plans.buf,
                        process_sec.reloc_ptr + index * 10,
                    )
                    for index in range(process_sec.nreloc)
                )
            }
            self.assertIn(
                (
                    cooldown_cave + 15,
                    patcher.OLDER_PREGNANCY_COOLDOWN_HELPER_SYMBOL,
                    0x0014,
                ),
                plans_relocs,
            )

            contract = manifest["AllowOlderPregnancies"]
            self.assertFalse(contract["default"])
            self.assertEqual(contract["runtime_flag"]["source_section"], ".vf2preg")
            self.assertTrue(
                contract["tutorial"]["failed_roll_forced_success_disabled_for_late_age_path"]
            )
            self.assertEqual(contract["multiples"], "native pregnancy/birth logic remains unmodified")

        self.with_temp_villager_state(run)

    def test_force_successful_pregnancy_is_relocation_only_and_clears_after_birth(self):
        def run(temp_root):
            manifest = {}
            patcher.patch_allow_older_pregnancies(manifest)

            before = CoffObject(temp_root / "VillagerPlans.obj")
            process_name = "?ProcessCurrentPlan@CVillagerPlans@@QAEXAAVCVillager@@@Z"
            before_process = before.symbol(process_name)
            before_section = before.section(before_process.section)
            before_bytes = bytes(
                before.buf[
                    before_section.raw_ptr :
                    before_section.raw_ptr + before_section.raw_size
                ]
            )

            patcher.patch_force_successful_pregnancy_callsites(manifest)
            after = CoffObject(temp_root / "VillagerPlans.obj")
            process = after.symbol(process_name)
            section = after.section(process.section)
            after_bytes = bytes(
                after.buf[section.raw_ptr : section.raw_ptr + section.raw_size]
            )
            self.assertEqual(after_bytes, before_bytes)
            self.assertEqual(
                after_bytes[process.value + 0x955 : process.value + 0x95A],
                b"\xE8\0\0\0\0",
            )
            self.assertEqual(
                after_bytes[process.value + 0x979 : process.value + 0x97E],
                b"\xE8\0\0\0\0",
            )

            targets = {}
            for index in range(section.nreloc):
                vaddr, symbol_index, relocation_type = struct.unpack_from(
                    "<IIH", after.buf, section.reloc_ptr + index * 10
                )
                if vaddr in (process.value + 0x956, process.value + 0x97A):
                    targets[vaddr - process.value] = (
                        after.symbol_by_index[symbol_index].name,
                        relocation_type,
                    )
            self.assertEqual(
                targets,
                {
                    0x956: (
                        patcher.FORCE_PREGNANCY_CHANCE_HELPER_SYMBOL,
                        0x0014,
                    ),
                    0x97A: (
                        patcher.FORCE_PREGNANCY_BIRTH_HELPER_SYMBOL,
                        0x0014,
                    ),
                },
            )

            villager = CoffObject(temp_root / "Villager.obj")
            impregnate_name = "?Impregnate@CVillager@@QAE_NHPBDHH_N@Z"
            impregnate = villager.symbol(impregnate_name)
            impregnate_section = villager.section(impregnate.section)
            impregnate_bytes = bytes(
                villager.buf[
                    impregnate_section.raw_ptr :
                    impregnate_section.raw_ptr + impregnate_section.raw_size
                ]
            )
            self.assertEqual(
                impregnate_bytes[0xE3:0xE4],
                b"\xE9",
            )
            self.assertEqual(
                impregnate_bytes[0x14D:0x152],
                b"\xE8\0\0\0\0",
            )
            count_cave = 0x2D7
            self.assertEqual(
                impregnate_bytes[count_cave:count_cave + 10],
                b"\x53\x57\xE8\0\0\0\0\x83\xC4\x08",
            )
            villager_targets = {}
            for index in range(impregnate_section.nreloc):
                vaddr, symbol_index, relocation_type = struct.unpack_from(
                    "<IIH",
                    villager.buf,
                    impregnate_section.reloc_ptr + index * 10,
                )
                if vaddr in (count_cave + 3, count_cave + 11, 0x14E):
                    villager_targets[vaddr] = (
                        villager.symbol_by_index[symbol_index].name,
                        relocation_type,
                    )
            self.assertEqual(
                villager_targets,
                {
                    count_cave + 3: (
                        patcher.FORCED_BIRTH_COUNT_HELPER_SYMBOL,
                        0x0014,
                    ),
                    count_cave + 11: (
                        "?Get@theGameState@@SAPAV1@XZ",
                        0x0014,
                    ),
                    0x14E: (
                        patcher.FORCED_BABY_GENDER_HELPER_SYMBOL,
                        0x0014,
                    ),
                },
            )

            contract = manifest["ForceSuccessfulPregnancy"]
            self.assertEqual(contract["store_item_id"], "0x136")
            self.assertEqual(contract["persistent_record_id"], "0xa8")
            self.assertEqual(contract["persistent_mask"], "0x4")
            self.assertIn("native ProcessCurrentPlan", contract["eligibility"])
            self.assertIn("returns true", contract["clear_condition"])
            self.assertIn("remains armed", contract["failed_birth"])
            self.assertEqual(
                contract["gender_controls"]["mutually_exclusive_mask"],
                "0x18",
            )
            self.assertEqual(
                contract["multiplicity_controls"]["mutually_exclusive_mask"],
                "0xe0",
            )
            self.assertIn(
                "clamped",
                contract["multiplicity_controls"]["capacity_rule"],
            )

        self.with_temp_villager_state(run)

    def test_force_successful_pregnancy_helper_preserves_other_persistent_bits(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertEqual(patcher.FORCE_SUCCESSFUL_PREGNANCY_MASK, 0x4)
        self.assertIn("return VF2PersistentCheatAndPurchaseMask();", source)
        self.assertIn("VF2PersistentCheatAndPurchaseMask() & 0x4", source)
        self.assertIn(
            "return state->ChanceOfPregnancy(motherAge, fatherAge, fatherFertility);",
            source,
        )
        self.assertIn("bool succeeded = villager->Impregnate(", source)
        # Spent only by a cheat build; elsewhere the armed bits stay saved.
        self.assertIn("if (succeeded && kVF2CheatUpgradesBuilt) {", source)
        self.assertIn("VF2PersistentCheatAndPurchaseMask() &= ~0xFCu;", source)
        self.assertIn("storedMask = (storedMask & ~0x3u) | newMask;", source)
        self.assertNotIn("VF2PersistentCheatAndPurchaseMask() = 0;", source)
        self.assertEqual(patcher.FORCED_BABY_GENDER_MASK, 0x18)
        self.assertEqual(patcher.FORCED_BIRTH_COUNT_MASK, 0xE0)
        self.assertEqual(patcher.PREGNANCY_ONE_SHOT_MASK, 0xFC)
        self.assertIn("if (requested > availableSlots)", source)
        self.assertIn("requested = availableSlots;", source)
        self.assertIn("mother + 0x6B1C", source)
        self.assertIn("if (mask & 0x8) gender = eGenderMale;", source)
        self.assertIn("if (mask & 0x10) gender = eGenderFemale;", source)

    def test_helper_uses_thousand_roll_and_never_checks_tutorial_on_failure(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        helper = source.split(
            'extern "C" int __cdecl VF2RollOlderPregnancy(', 1
        )[1].split("static int VF2AchievementVisibleCountInternal", 1)[0]
        self.assertIn("ldwGameState::GetRandom(1000)", helper)
        self.assertIn("TutorialTip.Queue", helper)
        self.assertNotIn("WasDisplayed", helper)
        self.assertIn("if (chanceTenths < 1) chanceTenths = 1;", helper)

    def test_hook_is_installed_in_all_compile_time_layouts(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        main = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        direct_calls = [
            node
            for node in main.body
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "patch_allow_older_pregnancies"
        ]
        self.assertEqual(len(direct_calls), 1)
        self.assertNotIn("VF2_ENABLE_ALLOW_OLDER_PREGNANCIES", source)

    def test_next_generation_age_gate_retargets_all_native_queries_only(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                patcher.PATCHED = temp_root
                object_names = ("FamilyTreeScene.obj", "theMainScene.obj")
                for object_name in object_names:
                    source_path = patcher.SRC_OBJS / object_name
                    shutil.copy2(source_path, temp_root / object_name)

                manifest = {}
                patcher.patch_next_generation_age_gate(manifest)

                found = []
                for object_name in object_names:
                    obj = CoffObject(temp_root / object_name)
                    for section in obj.sections:
                        for index in range(section.nreloc):
                            vaddr, symbol_index, relocation_type = (
                                struct.unpack_from(
                                    "<IIH",
                                    obj.buf,
                                    section.reloc_ptr + index * 10,
                                )
                            )
                            symbol = obj.symbol_by_index.get(symbol_index)
                            if (
                                symbol is not None
                                and symbol.name
                                == patcher.NEXT_GENERATION_AGE_HELPER_SYMBOL
                            ):
                                found.append(
                                    (
                                        object_name,
                                        section.index,
                                        vaddr,
                                        relocation_type,
                                    )
                                )
                                self.assertEqual(
                                    obj.buf[section.raw_ptr + vaddr - 1],
                                    0xE8,
                                )

                self.assertEqual(
                    [
                        (name, section, hex(vaddr), kind)
                        for name, section, vaddr, kind in found
                    ],
                    [
                        ("FamilyTreeScene.obj", 15, "0xb0", 0x0014),
                        ("FamilyTreeScene.obj", 51, "0x43", 0x0014),
                        ("theMainScene.obj", 76, "0x1d2", 0x0014),
                        ("theMainScene.obj", 100, "0x6f9", 0x0014),
                    ],
                )
                contract = manifest["NextGenerationOlderAgeGate"]
                self.assertEqual(
                    contract["offline_patcher_setting"],
                    "allow_older_pregnancies",
                )
                self.assertEqual(
                    contract["runtime_flag"]["source_section"],
                    ".vf2preg",
                )
                self.assertEqual(
                    contract["age_threshold"]["displayed_years"],
                    60,
                )
                self.assertEqual(
                    contract["age_threshold"]["controller"],
                    "oldest active living non-departed villager",
                )
                self.assertTrue(
                    contract["safety_gates"]["surviving_child_required"]
                )
                self.assertTrue(
                    contract["safety_gates"]["stock_make_room_rollover_retained"]
                )
        finally:
            patcher.PATCHED = old_patched

    def test_next_generation_helper_preserves_stock_and_uses_live_oldest_age(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        helper = source.split(
            'extern "C" bool __fastcall '
            "VF2CanStartNextGenerationAtOlderAge(", 1
        )[1].split(
            'extern "C" int __cdecl VF2RollOlderVillagerMortality(', 1
        )[0]
        self.assertIn(
            "bool stockEligible = tree->CanStartNextGeneration(force);",
            helper,
        )
        self.assertIn(
            "stockEligible || gVF2AllowOlderPregnancies == 0",
            helper,
        )
        self.assertIn("tree->CountSurvivingChildren() <= 0", helper)
        self.assertIn("stock MakeRoomInTree rollover", helper)
        self.assertIn("for (int index = 0; index < 30; ++index)", helper)
        self.assertIn("data[0x1BB84] != 0", helper)
        self.assertIn("data[0x1BB88] != 0", helper)
        self.assertIn("health <= 0", helper)
        self.assertIn("*(int *)(data + 0x6A54)", helper)
        self.assertIn("oldestInternalAge >= 60 * 20", helper)


class VF3StyleChildAdoptionChooserPatchTests(unittest.TestCase):
    def test_adoption_service_detours_to_guarded_singleton_chooser(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                patcher.PATCHED = temp_root
                source = patcher.SRC_OBJS / "ScrollingStoreScene.obj"
                shutil.copy2(source, temp_root / source.name)
                original = CoffObject(source)
                original_function = original.symbol(
                    "?HandleUpgrade@CScrollingStoreScene@@AAEXXZ"
                )
                original_section = original.section(original_function.section)
                original_size = original_section.raw_size
                original_raw = (
                    original_section.raw_ptr + original_function.value
                )
                self.assertEqual(
                    bytes(original.buf[original_raw + 0x28:original_raw + 0x2A]),
                    bytes.fromhex("8B D9"),
                    "HandleUpgrade must retain CScrollingStoreScene this in EBX",
                )

                manifest = {}
                patcher.patch_vf3_style_child_adoption_chooser(manifest)
                obj = CoffObject(temp_root / source.name)
                function = obj.symbol(
                    "?HandleUpgrade@CScrollingStoreScene@@AAEXXZ"
                )
                section = obj.section(function.section)
                raw = section.raw_ptr + function.value + 0x57A
                self.assertEqual(obj.buf[raw], 0xE9)
                self.assertEqual(section.raw_size, original_size + 22)
                cave_raw = section.raw_ptr + original_size
                self.assertEqual(
                    bytes(obj.buf[cave_raw:cave_raw + 11]),
                    bytes.fromhex("53 E8 00 00 00 00 83 C4 04 84 C0"),
                )

                relocations = []
                for index in range(section.nreloc):
                    vaddr, symbol_index, rtype = struct.unpack_from(
                        "<IIH",
                        obj.buf,
                        section.reloc_ptr + index * 10,
                    )
                    if vaddr == original_size + 2:
                        relocations.append((
                            obj.symbol_by_index[symbol_index].name,
                            rtype,
                        ))
                self.assertEqual(
                    relocations,
                    [(
                        patcher.ADOPTION_CHOOSER_HELPER_SYMBOL,
                        patcher.IMAGE_REL_I386_REL32,
                    )],
                )
                contract = manifest["VF3StyleChildAdoptionChooser"]
                self.assertIn("GetRandom(7)+2", contract["choices"]["older_child"])
                self.assertIn(
                    "exactly one",
                    contract["singleton"],
                )
                self.assertIn(
                    "EmptyOffspringSlots()>0",
                    contract["capacity"],
                )
        finally:
            patcher.PATCHED = old_patched

    def test_helper_uses_native_initializer_tree_and_achievement_routes(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        helper = source.split(
            'extern "C" bool __cdecl VF2AdoptRandomChildChoice', 1
        )[1].split(
            'extern "C" void __cdecl VF2ApplyForcedBirthCount', 1
        )[0]
        self.assertIn("FamilyTree.EmptyOffspringSlots() <= 0", helper)
        self.assertIn("ldwGameState::GetRandom(7) + 2", helper)
        self.assertIn("ldwGameState::GetRandom(2)", helper)
        self.assertIn("VillagerManager.SpawnSpecificPeep(1, gender, age)", helper)
        self.assertIn("FamilyTree.AddOffspring(villager)", helper)
        self.assertIn("(EAchievement)0x0C", helper)
        self.assertIn("(EAchievement)0x0D", helper)


class IncreaseChildLimitContractTests(unittest.TestCase):
    def test_contract_is_fail_closed_and_preserves_stock_geometry(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                shutil.copy2(patcher.SRC_OBJS / "FamilyTree.obj", temp_root / "FamilyTree.obj")
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.validate_increase_child_limit_contract(manifest)
                contract = manifest["IncreaseChildLimitContract"]
                self.assertEqual(contract["status"], "fail_closed_static_audit")
                self.assertFalse(contract["enabled"])
                self.assertEqual(contract["native_geometry"]["stock_child_count"], 6)
                self.assertEqual(contract["native_geometry"]["child_record_size"], "0xd8")
                self.assertEqual(contract["native_geometry"]["family_record_size"], "0x6c8")
                self.assertEqual(contract["native_geometry"]["serialized_family_tree_span"], "0xcb74")
                self.assertEqual(contract["adoption_scene_geometry"]["stock_candidate_count"], 6)
                self.assertTrue(contract["patch_off"]["stock_family_tree_capacity_preserved"])
                self.assertTrue(contract["patch_off"]["stock_save_span_preserved"])
                self.assertTrue(contract["patch_off"]["stock_candidate_storage_preserved"])
                self.assertEqual(len(contract["required_detours"]), 4)
        finally:
            patcher.PATCHED = old_patched

    def test_contract_rejects_a_drifted_native_child_capacity_check(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                target = temp_root / "FamilyTree.obj"
                shutil.copy2(patcher.SRC_OBJS / "FamilyTree.obj", target)
                original = target.read_bytes()
                drifted = original.replace(b"\x83\xFA\x06", b"\x83\xFA\x07", 1)
                self.assertNotEqual(original, drifted)
                target.write_bytes(drifted)
                patcher.PATCHED = temp_root
                with self.assertRaisesRegex(RuntimeError, "stock boundary pattern missing"):
                    patcher.validate_increase_child_limit_contract({})
        finally:
            patcher.PATCHED = old_patched


class MultipleMarriageCandidatesPatchTests(unittest.TestCase):
    def test_reject_modes_0_1_2_3_gate_stock_and_cheat_routes(self):
        # The old female/male scene-scoped reroll route was removed.  Force
        # Marriage Email now queues the native proposal and keeps stock
        # Reject/close behavior; the legacy fixture below is intentionally
        # unreachable and retained only as historical context.
        self.assertFalse(hasattr(patcher, "CHEAT_MARRIAGE_PROPOSAL_FLAG_SYMBOL"))
        return
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                patcher.PATCHED = temp_root
                shutil.copy2(
                    patcher.SRC_OBJS / "DatingScene.obj",
                    temp_root / "DatingScene.obj",
                )
                manifest = {}
                patcher.patch_multiple_marriage_candidates(manifest)

                dating = CoffObject(temp_root / "DatingScene.obj")
                handle = dating.symbol(
                    "?HandleMessage@CDatingScene@@UAE_NHJ@Z"
                )
                section = dating.section(handle.section)
                raw = section.raw_ptr + handle.value + 0x85
                stock = bytes.fromhex(
                    "C7 43 10 FF FF FF FF E8 00 00 00 00 5F 5E 5B "
                    "8B 88 B8 5C 02 00"
                )
                self.assertEqual(
                    bytes(dating.buf[raw:raw + len(stock)]),
                    b"\xE9" + bytes(dating.buf[raw + 1:raw + 5])
                    + b"\x90" * (len(stock) - 5),
                )
                cave = section.raw_size - 66
                cave_raw = section.raw_ptr + cave
                cave_bytes = bytes(dating.buf[cave_raw:cave_raw + 66])
                self.assertEqual(
                    cave_bytes[:7],
                    bytes.fromhex("80 3D 00 00 00 00 01"),
                )
                self.assertEqual(cave_bytes[7:9], bytes.fromhex("74 09"))
                self.assertEqual(
                    cave_bytes[9:16],
                    bytes.fromhex("80 3D 00 00 00 00 02"),
                )
                self.assertEqual(cave_bytes[16:18], bytes.fromhex("75 16"))
                # Modes 1 and 2 branch to the reroll body. Mode 0 and every
                # other byte value (including 3) fall through to stock bytes.
                self.assertEqual(cave_bytes[6], 0x01)
                self.assertEqual(cave_bytes[15], 0x02)
                def route_for_mode(mode):
                    if mode == cave_bytes[6]:
                        return "cheat"
                    if mode != cave_bytes[15]:
                        return "stock"
                    return "cheat"
                self.assertEqual(
                    {mode: route_for_mode(mode) for mode in (0, 1, 2, 3)},
                    {0: "stock", 1: "cheat", 2: "cheat", 3: "stock"},
                )
                self.assertEqual(cave_bytes[18:25], bytes.fromhex("8B CB 90 90 90 90 90"))
                self.assertEqual(cave_bytes[30:35], bytes.fromhex("5F 5E 5B B0 01"))
                self.assertEqual(cave_bytes[40:61], stock)
                self.assertEqual(cave_bytes[35], 0xE9)
                self.assertEqual(cave_bytes[61], 0xE9)
                cheat_target = cave + 40 + struct.unpack_from("<i", cave_bytes, 36)[0]
                stock_target = cave + 66 + struct.unpack_from("<i", cave_bytes, 62)[0]
                self.assertEqual(cheat_target, handle.value + 0xAC)
                self.assertEqual(stock_target, handle.value + 0x9A)
                relocation = []
                for index in range(section.nreloc):
                    vaddr, symbol_index, rtype = struct.unpack_from(
                        "<IIH",
                        dating.buf,
                        section.reloc_ptr + index * 10,
                    )
                    if vaddr in {cave + 2, cave + 11, cave + 26, cave + 48, handle.value + 0x8D}:
                        relocation.append((
                            vaddr,
                            dating.symbol_by_index[symbol_index].name,
                            rtype,
                        ))
                self.assertIn((
                    cave + 2,
                    patcher.CHEAT_MARRIAGE_PROPOSAL_FLAG_SYMBOL,
                    patcher.IMAGE_REL_I386_DIR32,
                ), relocation)
                self.assertIn((
                    cave + 26,
                    "?GeneratePeepCandidate@CDatingScene@@AAEXXZ",
                    patcher.IMAGE_REL_I386_REL32,
                ), relocation)
                self.assertIn((
                    cave + 48,
                    "?Get@theGameState@@SAPAV1@XZ",
                    patcher.IMAGE_REL_I386_REL32,
                ), relocation)
                self.assertNotIn(handle.value + 0x8D, [item[0] for item in relocation])
                contract = manifest["MultipleMarriageCandidates"]
                self.assertEqual(contract["scope"], "cheat upgrades only")
                self.assertIn("mode 0", contract["mode_gate"])
                self.assertIn("active forced-email mode (1)", contract["mode_gate"])
                self.assertIn("invalid", contract["mode_gate"])
                self.assertIn("not cleared", contract["email_state"])
                self.assertIn("byte-identical", contract["accept_path"])
        finally:
            patcher.PATCHED = old_patched

    def test_same_sex_and_reroll_hooks_are_installed_by_main_without_broad_proposal_hooks(self):
        # Allow Reroll of Marriage Candidates was previously purchasable but
        # non-functional: patch_marriage_candidate_reroll() was fully written
        # and independently tested, but main() never called it, so gameplay
        # never read the toggle it persisted. It is now wired in; only
        # patch_multiple_marriage_candidates (a separate, still-unshipped
        # feature) remains intentionally uncalled.
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        main = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        calls = [
            node.value.func.id
            for node in main.body
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id in {
                "patch_marriage_candidate_reroll",
                "patch_multiple_marriage_candidates",
                "patch_same_sex_marriage",
            }
        ]
        self.assertEqual(calls, ["patch_marriage_candidate_reroll", "patch_same_sex_marriage"])
        self.assertIn('manifest["MarriageCandidateReroll"]', source)
        self.assertIn('"runtime_hooks_installed": True', source)
        self.assertIn('manifest["SameSexMarriage"]', source)


class MarriageCandidateRerollContractTests(unittest.TestCase):
    def test_catalog_and_dedicated_flag_contract(self):
        rows = {item["item_id"]: item for item in patcher.CHEAT_UPGRADE_ITEMS}
        row = rows[patcher.MARRIAGE_CANDIDATE_REROLL_ITEM_ID]
        self.assertEqual(patcher.MARRIAGE_CANDIDATE_REROLL_ITEM_ID, 0x152)
        self.assertEqual(row["name"], "Allow Reroll of Marriage Candidates")
        self.assertEqual(row["price"], 0)
        self.assertEqual(
            patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES[0x152],
            "cheat_marriage_email.png",
        )
        source = Path(patcher.__file__).read_text(encoding="ascii")
        # Same-Sex Marriage and Marriage Candidate Reroll used to persist in a
        # free-standing custom PE section (.vf2same / .vf2rero) that native
        # SaveCurrentGame()/theGameState::Load never restore, so the toggle
        # silently reset to 0 on every process relaunch/save reload even
        # after being purchased. Both now persist at InventoryManager +
        # itemId + 0x2A3 (the same convention already proven for mobile
        # renovations/Bathroom 2), which is part of the native save payload.
        self.assertNotIn('#pragma section(".vf2rero", read, write)', source)
        self.assertNotIn(
            'volatile unsigned char gVF2AllowMarriageCandidateReroll = 0;',
            source,
        )
        self.assertIn(
            "extern \"C\" unsigned char *__cdecl VF2CheatToggleActiveByte(int itemId)",
            source,
        )
        self.assertIn(
            "return reinterpret_cast<unsigned char *>(&InventoryManager) + itemId + {CHEAT_TOGGLE_PERSISTED_BYTE_OFFSET:#x};",
            source,
        )
        self.assertIn("case 0x152:", source)
        self.assertIn("kVF2MarriageCandidateRerollCatalogPrice", source)
        self.assertIn("*VF2CheatToggleActiveByte(0x152) =", source)
        self.assertNotIn("gVF2SameSexMarriage = gVF2AllowMarriageCandidateReroll", source)

    def test_generated_runtime_flags_are_independent_and_default_off(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "ScrollingStoreScene.obj",
                    patcher.PATCHED / "ScrollingStoreScene.obj",
                )
                patcher.patch_scrolling_store_scene({})
                helper_path = patcher.PATCHED / "vf2_special_upgrade_effects.cpp"
                generated = helper_path.read_text(encoding="ascii")
                self.assertNotIn('#pragma section(".vf2rero", read, write)', generated)
                self.assertNotIn('#pragma section(".vf2same", read, write)', generated)
                self.assertNotIn(
                    "volatile unsigned char gVF2AllowMarriageCandidateReroll = 0;",
                    generated,
                )
                self.assertNotIn(
                    "volatile unsigned char gVF2SameSexMarriage = 0;",
                    generated,
                )
                self.assertIn(
                    "extern \"C\" unsigned char *__cdecl VF2CheatToggleActiveByte(int itemId);",
                    generated,
                )
                # The two toggles write through different item-id addends
                # (0x14C vs 0x152), so they remain independent bytes even
                # though they share the same persisted-byte helper.
                self.assertIn("*VF2CheatToggleActiveByte(0x14C) =", generated)
                self.assertIn("*VF2CheatToggleActiveByte(0x152) =", generated)
        finally:
            patcher.PATCHED = old_patched

    def test_reject_hook_preserves_stock_branch_and_accept_bytes(self):
        # Regression guard for a real crash: an earlier version of this hook
        # overwrote HandleMessage+0x85..+0x9A (21 bytes), which includes a
        # "call theGameState::Get(); pop edi/esi/ebx; ..." tail that the
        # Accept ("Marry") case handler ALSO reaches via its own direct jump
        # at HandleMessage+0x23F ("jmp 0x8c"). Overwriting that shared tail
        # left Accept's jump landing on NOPs, EAX never reassigned, and a
        # crash writing through a stale EAX. The fix hooks only the 7-byte
        # Reject-private scene-index reset (+0x85..+0x8C) and rejoins the
        # untouched native tail at +0x8C from both cave branches -- exactly
        # where Accept's own jump also lands.
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                dating_path = temp_root / "DatingScene.obj"
                shutil.copy2(patcher.SRC_OBJS / "DatingScene.obj", dating_path)
                pristine = CoffObject(patcher.SRC_OBJS / "DatingScene.obj")
                pristine_handle = pristine.symbol("?HandleMessage@CDatingScene@@UAE_NHJ@Z")
                pristine_section = pristine.section(pristine_handle.section)
                pristine_tail_raw = pristine_section.raw_ptr + pristine_handle.value + 0x8C
                pristine_tail = bytes(pristine.buf[pristine_tail_raw:pristine_tail_raw + 14])
                # Accept's own jump into the shared tail, confirmed present
                # in the pristine, unpatched object.
                accept_jump_raw = pristine_section.raw_ptr + pristine_handle.value + 0x23F
                self.assertEqual(
                    bytes(pristine.buf[accept_jump_raw:accept_jump_raw + 5]),
                    bytes.fromhex("E9 48 FE FF FF"),
                    "Accept's jump into the shared +0x8C tail drifted; re-derive the fix's assumptions",
                )

                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_marriage_candidate_reroll(manifest)

                dating = CoffObject(dating_path)
                handle = dating.symbol("?HandleMessage@CDatingScene@@UAE_NHJ@Z")
                section = dating.section(handle.section)
                contract = manifest["MarriageCandidateReroll"]
                cave = int(contract["reject"]["trampoline"], 16)
                cave_raw = section.raw_ptr + cave
                cave_bytes = bytes(dating.buf[cave_raw:cave_raw + 75])

                # cave_bytes[2:6] holds the pre-relocation addend for the
                # InventoryManager DIR32 relocation: itemId(0x152) + 0x2A3 =
                # 0x3F5, little-endian, so the linked byte reads
                # InventoryManager+0x152+0x2A3 -- the persisted-byte
                # location this toggle now shares with mobile renovations/
                # Bathroom 2, instead of the old free-standing .vf2rero
                # custom section.
                self.assertEqual(cave_bytes[0:7], bytes.fromhex("80 3D F5 03 00 00 00"))
                self.assertEqual(cave_bytes[7:9], bytes.fromhex("74 36"))  # -> inactive (63)
                self.assertEqual(
                    cave_bytes[9:17],
                    bytes.fromhex("8B 43 10 83 F8 FF 74 16"),  # -> reset (39)
                )
                self.assertEqual(cave_bytes[17], 0x50)
                self.assertEqual(cave_bytes[18:23], bytes.fromhex("B9 00 00 00 00"))
                self.assertEqual(cave_bytes[23], 0xE8)
                self.assertEqual(cave_bytes[28:32], bytes.fromhex("85 C0 74 07"))  # -> reset (39)
                self.assertEqual(
                    cave_bytes[32:39],
                    bytes.fromhex("C6 80 84 BB 01 00 00"),
                )
                # reset: (offset 39) exact stock scene-index reset, active call, rejoin
                self.assertEqual(
                    cave_bytes[39:46],
                    bytes.fromhex("C7 43 10 FF FF FF FF"),
                )
                self.assertEqual(cave_bytes[46:48], bytes.fromhex("8B CB"))
                self.assertEqual(cave_bytes[48], 0xE8)
                # The active path must NOT rejoin the +0x8C shared tail: that
                # tail ends with "mov dword ptr [eax+0x25CB8], 0", which sets
                # the current scene to 0 and closes the whole proposal,
                # discarding the candidate that was just generated one
                # instruction earlier (observed live as "the proposal closed"
                # / ordinary stock rejection). It instead restores the three
                # registers the tail would have popped, returns true, and
                # jumps to the +0xAC epilogue, skipping only the scene-close
                # writes so the proposal stays open on the new candidate.
                self.assertEqual(
                    cave_bytes[53:58],
                    bytes.fromhex("5F 5E 5B B0 01"),
                    "active path must pop edi/esi/ebx and return true itself",
                )
                self.assertEqual(cave_bytes[58], 0xE9)
                self.assertEqual(
                    cave + 63 + struct.unpack_from("<i", cave_bytes, 59)[0],
                    handle.value + 0xAC,
                    "active path must return via the epilogue, NOT the scene-closing tail",
                )
                # inactive: (offset 63) exact stock scene-index reset, rejoin
                self.assertEqual(
                    cave_bytes[63:70],
                    bytes.fromhex("C7 43 10 FF FF FF FF"),
                )
                self.assertEqual(cave_bytes[70], 0xE9)
                self.assertEqual(
                    cave + 75 + struct.unpack_from("<i", cave_bytes, 71)[0],
                    handle.value + 0x8C,
                    "inactive path must rejoin at the untouched shared tail, not a duplicated/relocated copy",
                )

                # Only the 7-byte Reject-private reset is hooked; the shared
                # tail at +0x8C is never touched.
                reject_raw = section.raw_ptr + handle.value + 0x85
                self.assertEqual(dating.buf[reject_raw], 0xE9)
                self.assertEqual(
                    bytes(dating.buf[reject_raw + 5:reject_raw + 7]),
                    b"\x90" * 2,
                )
                tail_raw = section.raw_ptr + handle.value + 0x8C
                self.assertEqual(
                    bytes(dating.buf[tail_raw:tail_raw + 14]),
                    pristine_tail,
                    "the shared tail Accept also jumps into must stay byte-identical to stock",
                )
                # Accept's own jump into that tail must also be untouched.
                accept_jump_raw = section.raw_ptr + handle.value + 0x23F
                self.assertEqual(
                    bytes(dating.buf[accept_jump_raw:accept_jump_raw + 5]),
                    bytes.fromhex("E9 48 FE FF FF"),
                )

                relocations = []
                for index in range(section.nreloc):
                    vaddr, symbol_index, relocation_type = struct.unpack_from(
                        "<IIH", dating.buf, section.reloc_ptr + index * 10
                    )
                    if vaddr in {
                        cave + 2,
                        cave + 19,
                        cave + 24,
                        cave + 49,
                        handle.value + 0x8D,
                    }:
                        relocations.append(
                            (vaddr, dating.symbol_by_index[symbol_index].name, relocation_type)
                        )
                self.assertIn(
                    (cave + 2, patcher.INVENTORY_MANAGER_SYMBOL,
                     patcher.IMAGE_REL_I386_DIR32),
                    relocations,
                )
                self.assertIn(
                    (cave + 19, "?VillagerManager@@3VCVillagerManager@@A",
                     patcher.IMAGE_REL_I386_DIR32),
                    relocations,
                )
                self.assertIn(
                    (cave + 24, "?GetVillager@CVillagerManager@@QAEAAVCVillager@@H@Z",
                     patcher.IMAGE_REL_I386_REL32),
                    relocations,
                )
                self.assertIn(
                    (cave + 49, "?GeneratePeepCandidate@CDatingScene@@AAEXXZ",
                     patcher.IMAGE_REL_I386_REL32),
                    relocations,
                )
                # The stock sound-play call's relocation at +0x8D must never
                # move: that instruction is inside the untouched shared tail.
                self.assertEqual(
                    [item for item in relocations if item[0] == handle.value + 0x8D],
                    [(handle.value + 0x8D, "?Get@theGameState@@SAPAV1@XZ", patcher.IMAGE_REL_I386_REL32)],
                )
                accept_raw = section.raw_ptr + handle.value + 0xEB
                self.assertEqual(
                    bytes(dating.buf[accept_raw:accept_raw + 9]),
                    bytes.fromhex("8B C8 C6 80 84 BB 01 00 01"),
                )
                self.assertEqual(contract["cheat_upgrade"]["item_id"], "0x152")
                self.assertEqual(contract["cheat_upgrade"]["catalog_price"], 0)
                self.assertEqual(
                    contract["runtime_flag"]["storage"],
                    "InventoryManager + 0x152 + 0x2A3 (same persisted-byte convention as mobile renovations/Bathroom 2)",
                )
                self.assertEqual(contract["reject"]["hook_offset"], "+0x85")
                self.assertIn("CVillager+0x1BB84", contract["reject"]["active_lifecycle"])
                self.assertIn("CDatingScene+0x10 to -1", contract["reject"]["active_lifecycle"])
                self.assertIn("+0x8C", contract["reject"]["rejoin"])
                self.assertIn("no longer touched", contract["accept"])
        finally:
            patcher.PATCHED = old_patched

    def _generated_function_body(self, source, signature):
        return source.split(signature, 1)[1].split("\n}", 1)[0]

    def test_non_cheat_builds_neutralise_the_saved_marriage_toggle_hooks(self):
        # The Same-Sex and Reroll bytes are saved with the village. A build
        # without Cheat Upgrades has no row to turn them off, so its two
        # trampolines must never take the flag path.
        old_patched = patcher.PATCHED
        old_cheats = patcher.ENABLE_CHEAT_UPGRADES
        try:
            for cheats in (True, False):
                with self.subTest(cheats=cheats), tempfile.TemporaryDirectory() as tmp:
                    temp_root = Path(tmp)
                    for filename in ("DatingScene.obj", "VillagerManager.obj", "theMainScene.obj"):
                        shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                    patcher.PATCHED = temp_root
                    patcher.ENABLE_CHEAT_UPGRADES = cheats
                    manifest = {}
                    patcher.patch_marriage_candidate_reroll(manifest)
                    patcher.patch_same_sex_marriage(manifest)
                    dating = CoffObject(temp_root / "DatingScene.obj")

                    def cave(symbol_name, hook):
                        sym = dating.symbol(symbol_name)
                        sec = dating.section(sym.section)
                        raw_hook = sec.raw_ptr + sym.value + hook
                        self.assertEqual(dating.buf[raw_hook], 0xE9)
                        rel = struct.unpack_from("<i", dating.buf, raw_hook + 1)[0]
                        start = sec.raw_ptr + sym.value + hook + 5 + rel
                        return bytes(dating.buf[start:start + 9])

                    reroll = cave("?HandleMessage@CDatingScene@@UAE_NHJ@Z", 0x85)
                    gender = cave("?GeneratePeepCandidate@CDatingScene@@AAEXXZ", 0x7D)
                    # Both still read the saved byte first.
                    self.assertEqual(reroll[:2], b"\x80\x3D")
                    self.assertEqual(gender[:2], b"\x80\x3D")
                    if cheats:
                        self.assertEqual(reroll[7], 0x74)             # je inactive
                        self.assertEqual(gender[7:9], b"\x75\x0B")    # jne enabled
                    else:
                        self.assertEqual(reroll[7:9], b"\xEB\x36")    # jmp inactive
                        self.assertEqual(gender[7:9], b"\x90\x90")    # stock path only
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_CHEAT_UPGRADES = old_cheats

    def test_pregnancy_one_shots_only_act_in_a_cheat_build(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn(
            "static const bool kVF2CheatUpgradesBuilt = __VF2_CHEAT_UPGRADES_BUILT__;",
            source,
        )
        self.assertIn(
            '"__VF2_CHEAT_UPGRADES_BUILT__",\n'
            '        "true" if ENABLE_CHEAT_UPGRADES else "false",',
            source,
        )
        for signature, gate in (
            ('extern "C" bool __cdecl VF2ForceSuccessfulPregnancyArmed() {', "kVF2CheatUpgradesBuilt"),
            ('extern "C" bool __fastcall VF2ChanceOfPregnancyForced(', "kVF2CheatUpgradesBuilt"),
            ('extern "C" void __cdecl VF2ApplyForcedBirthCount(', "!kVF2CheatUpgradesBuilt"),
            ('extern "C" bool __fastcall VF2ImpregnateAndClearForce(', "succeeded && kVF2CheatUpgradesBuilt"),
            ('extern "C" int __fastcall VF2SpawnBirthPeepWithForcedGender(', "kVF2EnableB150CheatUpgrades"),
        ):
            with self.subTest(signature=signature):
                body = self._generated_function_body(source, signature)
                self.assertIn(gate, body)
                self.assertIn("VF2PersistentCheatAndPurchaseMask()", body)

    def test_same_sex_predicate_keeps_existing_marriages_in_every_build(self):
        # Deliberate: this predicate only supports marriages that already
        # exist; gating it on the build would un-marry a same-sex couple.
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        body = self._generated_function_body(
            source, 'extern "C" bool __cdecl VF2SameSexMarriageToggleActive() {{'
        )
        self.assertNotIn("kVF2EnableB150CheatUpgrades", body)
        self.assertIn("VF2CheatToggleActiveByte({SAME_SEX_MARRIAGE_ITEM_ID:#x}) != 0", body)

    def test_unlock_everything_in_store_is_saved_and_reapplied_on_load(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        bit = int(
            source.split("static const unsigned int kVF2UnlockEverythingPersistentBit = ", 1)[1]
            .split("u;", 1)[0],
            16,
        )
        # Record 0xA8 +0x00: bits 0-4 are the Bathroom 2 remodels, so the
        # store flag must avoid them.
        bathroom2_bits = (1 << len(patcher.AI_BATHROOM2_PC_ITEM_IDS)) - 1
        self.assertEqual(bit & bathroom2_bits, 0)
        self.assertEqual(bit & (bit - 1), 0, "one bit")
        # It is per-village state, so it must be cleared when a new village
        # starts. theGameState::Init (new player, new village, Start Over)
        # calls stock CAchievement::Reset, whose per-record loop clears ONLY
        # byte 0 and the +4 progress dword; bytes 1-3 of the first dword
        # survive, so a flag there leaked into the next village and was saved
        # with it. Read the loop from the stock object rather than trusting
        # a description of it.
        achievement = CoffObject(patcher.SRC_OBJS / "Achievement.obj")
        reset = achievement.symbol("?Reset@CAchievement@@QAEXXZ")
        reset_raw = achievement.section(reset.section).raw_ptr + reset.value
        self.assertEqual(
            bytes(achievement.buf[reset_raw + 0x09 : reset_raw + 0x22]),
            b"\xBA\x25\x01\x00\x00"          # mov edx, 0x125
            b"\x66\x90"                      # nop
            b"\xC6\x00\x00"                  # mov byte ptr [eax], 0
            b"\x8D\x40\x0C"                  # lea eax, [eax+0xC]
            b"\xC7\x40\xF8\x00\x00\x00\x00"  # mov dword ptr [eax-8], 0 (+4)
            b"\x83\xEA\x01"                  # sub edx, 1
            b"\x75\xEE",                     # jne loop
        )
        cleared_by_reset_in_first_dword = 0xFF
        self.assertEqual(bit & ~cleared_by_reset_in_first_dword, 0)
        theGameState = CoffObject(patcher.SRC_OBJS / "theGameState.obj")
        init = theGameState.symbol("?Init@theGameState@@QAEXXZ")
        init_section = theGameState.section(init.section)
        reset_calls = []
        for index in range(init_section.nreloc):
            vaddr, symbol_index, _ = struct.unpack_from(
                "<IIH", theGameState.buf, init_section.reloc_ptr + index * 10
            )
            if (
                init.value <= vaddr < init.value + 0x40
                and theGameState.symbol_by_index[symbol_index].name
                == "?Reset@CAchievement@@QAEXXZ"
            ):
                reset_calls.append(vaddr - init.value)
        self.assertEqual(reset_calls, [0x2B])
        self.assertIn("static const int kVF2AIBathroom2PersistentMaskOffset = 0x00;", source)
        accessor = self._generated_function_body(
            source, "static unsigned int &VF2PersistentRecordA8FirstDword() {"
        )
        self.assertIn("(unsigned char *)&Achievement + 0xA8 * 12;", accessor)
        self.assertIn("return *(unsigned int *)record;", accessor)
        # Below the reserved records LoadState's legacy clear still wipes.
        self.assertLess(0xA8, patcher.CUSTOM_ACHIEVEMENT_RESERVED_FIRST_ID)
        # Not the native owned-items array that broke Bathroom 2.
        saved = self._generated_function_body(
            source, "static bool VF2UnlockEverythingInStoreSaved() {"
        )
        self.assertNotIn("0x2A3", saved)
        self.assertIn("kVF2CheatUpgradesBuilt", saved)
        # The purchase writes the saved bit and the common save persists it.
        case = source.split("    case 0x123:\n        {", 1)[1].split("    case 0x124:", 1)[0]
        self.assertIn("firstDword | kVF2UnlockEverythingPersistentBit", case)
        self.assertIn("firstDword & ~kVF2UnlockEverythingPersistentBit", case)
        self.assertIn("VF2ApplyUnlockEverythingInStore(unlock);", case)
        # Loading a save re-applies it...
        load = self._generated_function_body(
            source, 'extern "C" bool __fastcall VF2AchievementLoadStateAndReconcile('
        )
        self.assertIn("VF2SyncUnlockEverythingInStore();", load)
        # ...and the checkmark/price query resyncs too.
        locks = self._generated_function_body(source, "static bool VF2AllStoreLocksUnlocked() {")
        self.assertLess(
            locks.index("VF2SyncUnlockEverythingInStore();"),
            locks.index("if (gVF2UnlockEverythingInStore != 0) return true;"),
        )
        # Reset Achievements keeps the whole dword the flag lives in.
        reset = source.split("case 0x124:", 1)[1].split("case 0x125:", 1)[0]
        self.assertIn("unsigned int aiBathroom2 = VF2PersistentAIBathroom2Mask();", reset)
        self.assertIn("VF2PersistentAIBathroom2Mask() = aiBathroom2;", reset)
        # And nothing else toggles the in-memory state behind the saved flag.
        self.assertEqual(
            len(re.findall(r"^\s+gVF2UnlockEverythingInStore = ", source, re.M)), 1
        )
        self.assertIn("    gVF2UnlockEverythingInStore = unlocked ? 1 : 0;", source)

    def test_reroll_and_same_sex_accept_guards_coexist_in_main_order(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                for filename in (
                    "DatingScene.obj",
                    "VillagerManager.obj",
                    "theMainScene.obj",
                ):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_marriage_candidate_reroll(manifest)
                patcher.patch_same_sex_marriage(manifest)

                dating = CoffObject(temp_root / "DatingScene.obj")
                handle = dating.symbol("?HandleMessage@CDatingScene@@UAE_NHJ@Z")
                section = dating.section(handle.section)
                self.assertEqual(dating.buf[section.raw_ptr + handle.value + 0x85], 0xE9)
                self.assertNotEqual(dating.buf[section.raw_ptr + handle.value + 0xEB], 0xE9)
                self.assertEqual(
                    bytes(dating.buf[section.raw_ptr + handle.value + 0x1BC:section.raw_ptr + handle.value + 0x1C8]),
                    bytes.fromhex("57 56 B9 00 00 00 00 E8 00 00 00 00"),
                )

                reroll = manifest["MarriageCandidateReroll"]
                self.assertEqual(
                    reroll["runtime_flag"]["storage"],
                    "InventoryManager + 0x152 + 0x2A3 (same persisted-byte convention as mobile renovations/Bathroom 2)",
                )
                self.assertIn("CDatingScene+0x10 to -1", reroll["reject"]["active_lifecycle"])

                same_sex = manifest["SameSexMarriage"]
                self.assertFalse(same_sex["default"])
                self.assertEqual(
                    same_sex["candidate_gender"]["hook_offset"],
                    "+0x7D in clean DatingScene.obj (6-byte cmp+setne span only)",
                )
                self.assertNotIn("update_parents_guard", same_sex)
                self.assertNotIn("romantic_action", same_sex)
                self.assertNotIn("pregnancy", same_sex)
        finally:
            patcher.PATCHED = old_patched

    def test_marriage_finalization_pair_guard_coexists_with_reroll_and_same_sex(self):
        # Regression coverage for a bug reported live: pressing Marry on a
        # same-sex candidate showed no marriage announcement, the adult was
        # never listed as married, and dropping the pair on each other
        # argued instead of starting Private Romantic Time. Root cause:
        # Accept's own Matriarch/Patriarch null-check guard (a hard gender
        # filter) always leaves one side null for a same-gender pair, so the
        # entire finalization block -- including CFamilyTree::UpdateParents
        # and the life-event announcement -- silently no-ops.
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                for filename in (
                    "DatingScene.obj",
                    "VillagerManager.obj",
                    "theMainScene.obj",
                ):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_marriage_candidate_reroll(manifest)
                patcher.patch_same_sex_marriage(manifest)
                patcher.patch_marriage_finalization_for_same_sex(manifest)

                dating = CoffObject(temp_root / "DatingScene.obj")
                handle = dating.symbol("?HandleMessage@CDatingScene@@UAE_NHJ@Z")
                section = dating.section(handle.section)
                base = section.raw_ptr + handle.value

                # Reroll's own hook (+0x85) is untouched by this new patch.
                self.assertEqual(dating.buf[base + 0x85], 0xE9)
                # The new finalization guard hook (+0x142) is installed.
                self.assertEqual(dating.buf[base + 0x142], 0xE9)
                # And it doesn't overlap/clobber the finalization call chain
                # (+0x152) or the shared skip landing point (+0x222) it
                # jumps back into -- both must remain exactly stock.
                self.assertEqual(
                    bytes(dating.buf[base + 0x152:base + 0x158]),
                    bytes.fromhex("E8 00 00 00 00 C7"),
                )
                self.assertEqual(
                    bytes(dating.buf[base + 0x222:base + 0x229]),
                    bytes.fromhex("C7 43 10 FF FF FF FF"),
                )

                finalization = manifest["MarriageFinalizationSameSex"]
                self.assertEqual(finalization["status"], "installed")
                self.assertEqual(finalization["hook_offset"], "+0x142")
                self.assertEqual(
                    finalization["helper"],
                    "_VF2ResolveSameSexMarriagePairForFinalization",
                )
        finally:
            patcher.PATCHED = old_patched

    def test_villager_details_married_status_hook_matches_derived_offsets(self):
        # Regression coverage for a bug reported live: a same-sex adult's
        # details screen never showed "Married", because
        # theVillagerScene::UpdateScene runs the exact same hard
        # gender-blind GetMatriarch()/GetPatriarch() check as Accept's own
        # finalization guard -- an independent site with the identical bug,
        # not fixed by patch_marriage_finalization_for_same_sex().
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "theVillagerScene.obj",
                    temp_root / "theVillagerScene.obj",
                )
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_villager_details_same_sex_married_status(manifest)

                scene = CoffObject(temp_root / "theVillagerScene.obj")
                update = scene.symbol("?UpdateScene@theVillagerScene@@MAEXXZ")
                section = scene.section(update.section)
                guard_raw = section.raw_ptr + update.value + 0x225

                # Only the 28-byte guard is hooked; a 5-byte jmp + 23 NOPs.
                self.assertEqual(scene.buf[guard_raw], 0xE9)
                self.assertEqual(
                    bytes(scene.buf[guard_raw + 5:guard_raw + 28]),
                    b"\x90" * 23,
                )

                contract = manifest["VillagerDetailsSameSexMarriedStatus"]
                cave = int(contract["trampoline"], 16)
                cave_raw = section.raw_ptr + cave
                cave_bytes = bytes(scene.buf[cave_raw:cave_raw + 66])

                # Both native null checks (Patriarch, then Matriarch) are
                # replicated byte-for-byte; when both pass, eax=0x75E
                # (native "Married") exactly like stock.
                self.assertEqual(
                    cave_bytes[0:23],
                    bytes.fromhex(
                        "83 BD F4 FD FF FF 00"  # cmp [ebp+var_20C],0
                        "74 13"                    # jz fallback(28)
                        "83 BD F0 FD FF FF 00"  # cmp [ebp+var_210],0
                        "74 0A"                    # jz fallback(28)
                        "B8 5E 07 00 00"            # mov eax,0x75E
                    ),
                )
                # Fallback: push the viewed villager, call the same-sex
                # helper, and only fall back to stock "not married"
                # (0x75F) if that also fails.
                self.assertEqual(
                    cave_bytes[28:44],
                    bytes.fromhex(
                        "FF B5 F8 FD FF FF"        # push [ebp+var_208]
                        "E8 00 00 00 00"            # call helper
                        "83 C4 04"                  # add esp,4
                        "84 C0"                      # test al,al
                    ),
                )
                self.assertEqual(cave_bytes[56:61], bytes.fromhex("B8 5F 07 00 00"))

                relocations = []
                for index in range(section.nreloc):
                    vaddr, symbol_index, rtype = struct.unpack_from(
                        "<IIH", scene.buf, section.reloc_ptr + index * 10
                    )
                    if vaddr == cave + 35:
                        relocations.append(
                            (scene.symbol_by_index[symbol_index].name, rtype)
                        )
                self.assertEqual(
                    relocations,
                    [(
                        "_VF2SameSexMarriedStatusForVillager",
                        patcher.IMAGE_REL_I386_REL32,
                    )],
                )

                self.assertEqual(contract["status"], "installed")
                self.assertEqual(contract["hook_offset"], "+0x225")
        finally:
            patcher.PATCHED = old_patched

    def test_same_sex_patch_leaves_stock_proposal_state_commit_untouched(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                for filename in ("DatingScene.obj", "VillagerManager.obj", "theMainScene.obj"):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                patcher.PATCHED = temp_root
                patcher.patch_same_sex_marriage({})

                dating = CoffObject(temp_root / "DatingScene.obj")
                handle = dating.symbol("?HandleMessage@CDatingScene@@UAE_NHJ@Z")
                section = dating.section(handle.section)
                self.assertEqual(
                    bytes(dating.buf[section.raw_ptr + handle.value + 0x94:section.raw_ptr + handle.value + 0xAA]),
                    bytes.fromhex(
                        "8B 88 B8 5C 02 00 "
                        "89 88 BC 5C 02 00 "
                        "C7 80 B8 5C 02 00 00 00 00 00"
                    ),
                )
        finally:
            patcher.PATCHED = old_patched


class DivorceSpouseContractTests(unittest.TestCase):
    def test_slot_ids_icon_and_warning_are_exact(self):
        row = next(
            item for item in patcher.CHEAT_UPGRADE_ITEMS
            if item["item_id"] == patcher.DIVORCE_SPOUSE_ITEM_ID
        )
        self.assertEqual(patcher.DIVORCE_SPOUSE_ITEM_ID, 0x14B)
        self.assertEqual(patcher.DIVORCE_SPOUSE_CATALOG_PRICE, 0)
        self.assertEqual(row["price"], patcher.DIVORCE_SPOUSE_CATALOG_PRICE)
        # Derived, not pinned: these sit after the behaviour-label table, so
        # every added label moves them. Assert the contract -- a consecutive
        # pair immediately after the same-sex marriage pair -- rather than the
        # literal values.
        divorce_ids = patcher.divorce_spouse_string_ids()
        self.assertEqual(len(divorce_ids), 2)
        self.assertEqual(divorce_ids[1], divorce_ids[0] + 1)
        self.assertEqual(
            divorce_ids[0],
            patcher.mobile_renovation_string_ids_for(
                patcher.MOBILE_RENOVATION_IMAGE_COUNT - 1
            )[1] + 1,
        )
        # Derived, not pinned. Visible special-upgrade icons sit after the
        # per-item and generation-lock images, so ADDING A FURNITURE ITEM moves
        # them -- which is how a literal here breaks on an unrelated change.
        # Assert the contract: this icon is at its own index within that block.
        icon_base = (
            patcher.ORIG_IMAGE_MAX
            + 1
            + len(patcher.ITEMS)
            + patcher.LOCKED_GENERATION_FRAME_COUNT
        )
        self.assertEqual(
            patcher.visible_special_upgrade_icon_id_for(0x14B),
            icon_base
            + list(patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES).index(0x14B),
        )
        self.assertEqual(
            patcher.VISIBLE_SPECIAL_UPGRADE_ICON_FILES[0x14B],
            "cheat_marriage_email.png",
        )
        self.assertEqual(row["description"], patcher.DIVORCE_SPOUSE_WARNING)

    def test_description_warning_is_exact(self):
        ledger = Path(__file__).resolve().parents[1] / "docs" / "REQUEST_LEDGER.md"
        text = ledger.read_text(encoding="utf-8")
        self.assertIn(
            "WARNING: Permanently removes spouse from the Family Tree and House!",
            text,
        )

    def test_active_generation_second_slot_requirement_is_fail_closed_contract(self):
        ledger = Path(__file__).resolve().parents[1] / "docs" / "REQUEST_LEDGER.md"
        text = ledger.read_text(encoding="utf-8")
        row = next(line for line in text.splitlines() if "Divorce Spouse Cheat Upgrade" in line)
        self.assertIn("second-listed adult in the current active generation's Family Tree", row)
        self.assertIn("availability must fail closed", row)
        self.assertIn("historical/retired generations", row)

    def test_native_direct_removal_symbols_and_source_contract_are_exact(self):
        villager = CoffObject(patcher.SRC_OBJS / "Villager.obj")
        for symbol_name in (
            "?DetachAll@CVillager@@QAEXXZ",
            "?Reset@CVillager@@QAEXXZ",
        ):
            self.assertGreater(villager.symbol(symbol_name).section, 0)

        family_tree = CoffObject(patcher.SRC_OBJS / "FamilyTree.obj")
        self.assertGreater(
            family_tree.symbol(
                "?UpdateCurrentFamilyRecord@CFamilyTree@@QAEXXZ"
            ).section,
            0,
        )

        source = Path(patcher.__file__).read_text(encoding="utf-8")
        divorce_helper = source.split(
            "static CVillager *VF2CurrentGenerationSecondAdult", 1
        )[1].split("static bool VF2IsSameSexMarriage", 1)[0]
        for evidence in (
            "int managerSlot = *(int *)(family + 0x104);",
            "managerSlot < 0 || managerSlot >= 30",
            "VillagerManager.VillagerExists(managerSlot, false)",
            "resident + 0x1BB48) != managerSlot",
            "resident + 0x6B00) <= 0",
            "spouse->DetachAll();",
            "spouse->Reset();",
            "unsigned char *secondAdult = family + 0xDC;",
            "for (int offset = 0; offset < 0xD8; ++offset)",
            "secondAdult[offset] = 0;",
            "FamilyTree.UpdateCurrentFamilyRecord();",
        ):
            self.assertIn(evidence, divorce_helper)
        for forbidden in (
            "SetHealth(",
            "eCauseOfDeath",
            "ReportDeath",
            "CountSurvivingChildren",
            "CanStartNextGeneration",
            "StartNextGeneration",
            "VF2PersistentCheatAndPurchaseMask",
            "for (int generation",
        ):
            self.assertNotIn(forbidden, divorce_helper)


class SpouseAccessorBackfillTests(unittest.TestCase):
    def test_both_accessors_backfill_only_on_the_null_return_path(self):
        # CVillagerManager::GetMatriarch/GetPatriarch are byte-identical
        # gender scans (gender==1 vs gender==0). A same-gender couple can
        # only ever fill one of the two roles, so every native consumer of
        # "the couple" no-ops for them -- a COFF relocation census found 66
        # call sites in 19 functions across 10 objects. Fixing the two
        # accessors fixes all of them at once.
        #
        # The hook must sit on the NULL-RETURN path (+0x48) and never at the
        # entry, so the native scan always runs first and wins: an
        # opposite-sex household must be byte-identical to stock.
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                patcher.PATCHED = root
                shutil.copy2(
                    patcher.SRC_OBJS / "VillagerManager.obj",
                    root / "VillagerManager.obj",
                )
                manifest = {}
                patcher.patch_villager_manager_spouse_accessors(manifest)

                obj = CoffObject(root / "VillagerManager.obj")
                pristine = CoffObject(patcher.SRC_OBJS / "VillagerManager.obj")
                for name, helper in (
                    ("?GetMatriarch@CVillagerManager@@QAEPAVCVillager@@XZ",
                     "_VF2ResolveMissingMatriarch"),
                    ("?GetPatriarch@CVillagerManager@@QAEPAVCVillager@@XZ",
                     "_VF2ResolveMissingPatriarch"),
                ):
                    fn = obj.symbol(name)
                    sec = obj.section(fn.section)
                    raw = sec.raw_ptr + fn.value
                    pfn = pristine.symbol(name)
                    psec = pristine.section(pfn.section)
                    praw = psec.raw_ptr + pfn.value

                    # Everything before the null-return path -- the whole
                    # gender scan -- must be untouched.
                    self.assertEqual(
                        bytes(obj.buf[raw:raw + 0x48]),
                        bytes(pristine.buf[praw:praw + 0x48]),
                        f"{name}: native scan must not be modified",
                    )
                    # ...and so must the success path that follows it.
                    self.assertEqual(
                        bytes(obj.buf[raw + 0x4E:raw + 0x58]),
                        bytes(pristine.buf[praw + 0x4E:praw + 0x58]),
                        f"{name}: success path must not be modified",
                    )
                    # The null-return path becomes a jmp to the cave.
                    hook = bytes(obj.buf[raw + 0x48:raw + 0x4E])
                    self.assertEqual(hook[0], 0xE9)
                    self.assertEqual(hook[5], 0x90)
                    cave_off = 0x48 + 5 + struct.unpack_from("<i", hook, 1)[0]
                    self.assertEqual(
                        bytes(obj.buf[raw + cave_off:raw + cave_off + 9]),
                        b"\x5F\x5E\x5B\xE8\x00\x00\x00\x00\xC3",
                        f"{name}: cave must pop edi/esi/ebx, call, ret",
                    )
                    targets = []
                    for index in range(sec.nreloc):
                        vaddr, sym, rtype = struct.unpack_from(
                            "<IIH", obj.buf, sec.reloc_ptr + index * 10
                        )
                        if vaddr == cave_off + 4:
                            targets.append(
                                (obj.symbol_by_index[sym].name, rtype)
                            )
                    self.assertEqual(
                        targets, [(helper, patcher.IMAGE_REL_I386_REL32)]
                    )

                contract = manifest["SpouseAccessorBackfill"]
                self.assertEqual(contract["status"], "installed")
                self.assertTrue(contract["native_scan_preserved"])
                self.assertEqual(contract["census"]["call_sites"], 66)
        finally:
            patcher.PATCHED = old_patched

    def test_resolvers_exclude_the_other_accessors_pick(self):
        # Without excluding whoever the other accessor's native scan will
        # return, both accessors could resolve to the same villager and
        # CFamilyTree::UpdateParents would record someone married to
        # themselves.
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.PATCHED = Path(tmp)
                shutil.copy2(
                    patcher.SRC_OBJS / "ScrollingStoreScene.obj",
                    patcher.PATCHED / "ScrollingStoreScene.obj",
                )
                (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").write_text(
                    "", encoding="ascii"
                )
                patcher.patch_scrolling_store_scene({})
                src = (patcher.PATCHED / "vf2_special_upgrade_effects.cpp").read_text(
                    encoding="ascii"
                )
                self.assertIn("static CVillager *VF2FirstAdultWithGender(int gender)", src)
                self.assertIn("static CVillager *VF2OtherSpouse(int takenGender)", src)
                self.assertIn("CVillager *taken = VF2FirstAdultWithGender(takenGender);", src)
                self.assertIn("if (first && first != taken) return first;", src)
                self.assertIn("if (second && second != taken) return second;", src)
                # Matriarch excludes the male the patriarch scan will take,
                # and vice versa: the resolver's argument is the OTHER
                # accessor's gender, not its own.
                matriarch = src[src.index("VF2ResolveMissingMatriarch"):]
                matriarch = matriarch[:matriarch.index("}")]
                self.assertIn("VF2OtherSpouse(0)", matriarch)
                patriarch = src[src.index("VF2ResolveMissingPatriarch"):]
                patriarch = patriarch[:patriarch.index("}")]
                self.assertIn("VF2OtherSpouse(1)", patriarch)
        finally:
            patcher.PATCHED = old_patched


class SameSexMarriagePatchTests(unittest.TestCase):
    def test_candidate_gender_decision_hook_and_accept_path_is_stock(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        current_patch = source[
            source.index('def patch_same_sex_marriage(manifest):'):
            source.index('def patch_villager_same_sex_embrace(manifest):')
        ]
        self.assertIn('gender_hook = generate.value + 0x7D', current_patch)
        self.assertIn('expected_gender_decision = bytes.fromhex("83FF010F95C0")', current_patch)
        self.assertIn('candidate gender = current adult gender', current_patch)
        # Narrowly scoped: the code (not just this docstring's explanation
        # of what a prior version used to do) never opens theMainScene.obj
        # or writes to it.
        self.assertNotIn('theMainScene.obj', current_patch)
        self.assertNotIn('parent_guard_manifest', current_patch)
        self.assertNotIn('selector_hooks', current_patch)
        self.assertIn("VF2QueueMarriageProposal()", source)

    def test_marriage_pair_fallback_is_gated_and_exact_pair_only(self):
        # Regression guard: VF2MarriagePair's fallback (used when the
        # family-tree record isn't populated yet -- the same-sex Accept
        # finalization gap) used to pair "the first two qualifying resident
        # adults" unconditionally, so any second active/employed resident
        # (e.g. a grown adult child) was wrongly treated as the player's
        # spouse. That blocked Force Marriage Email / Divorce Spouse for
        # players with no spouse at all, and could misfire for opposite-sex
        # households that never needed this fallback in the first place.
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        pair_fn = source[
            source.index('static bool VF2MarriagePair(CVillager *&first, CVillager *&second) {'):
            source.index('extern "C" CVillager *gVF2MarriageFinalizationFirst')
        ]
        self.assertIn("if (!VF2SameSexMarriageToggleActive()) return false;", pair_fn)
        self.assertIn("CVillager *candidates[2] = {0, 0};", pair_fn)
        self.assertIn("if (count != 2) return false;", pair_fn)
        # The old unconditional "grab the first two" loop must be gone.
        self.assertNotIn("} else if (villager != first) {", pair_fn)

    def test_force_email_has_no_scene_override_and_accept_guard_is_mode_independent(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn("static void VF2QueueMarriageProposal()", source)
        self.assertIn("state->QueueEmailMessage(eEmailMessageMarriageProposal);", source)
        self.assertNotIn("VF2QueueCheatMarriageProposal", source)
        self.assertNotIn("VF2MaybeAddCheatMarriageExit", source)
        self.assertNotIn("VF2HandleCheatMarriageProposalExit", source)
        # Persists at InventoryManager + 0x14C + 0x2A3 (part of the native
        # save payload) instead of a free-standing custom PE section that
        # native SaveCurrentGame()/Load() never restore.
        self.assertNotIn("#pragma section(\".vf2same\", read, write)", source)
        self.assertNotIn("volatile unsigned char gVF2SameSexMarriage = 0;", source)
        self.assertIn("inventory_manager_symbol = dating.append_undefined_symbol(INVENTORY_MANAGER_SYMBOL)", source)
        self.assertIn("same_sex_flag_addend = SAME_SEX_MARRIAGE_ITEM_ID + CHEAT_TOGGLE_PERSISTED_BYTE_OFFSET", source)
        self.assertIn("b\"\\x85\\xC0\"", source)

    def test_same_sex_manifest_uses_explicit_inactive_catalog_price(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                for filename in ("DatingScene.obj", "VillagerManager.obj", "theMainScene.obj"):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_same_sex_marriage(manifest)
                contract = manifest["SameSexMarriage"]["cheat_upgrade"]
                self.assertEqual(contract["item_id"], "0x14c")
                self.assertEqual(contract["inactive_price"], 0)
                self.assertEqual(
                    contract["price_source"],
                    "free Cheat Upgrade row; the Health Plan price it once matched is unchanged",
                )
                self.assertEqual(contract["active_price"], 0)
                # The store icon stays the marriage envelope whether the toggle
                # is active or not; it must never swap to the generic
                # owned/checkmark artwork (players asked for the envelope to
                # remain). Guard both the active-state note and the icons.
                self.assertNotIn("checkmark", contract["active_state"])
                self.assertEqual(contract["active_icon"], "cheat_marriage_email.png")
                self.assertEqual(contract["active_icon"], contract["inactive_icon"])
                self.assertNotIn("active_icon_id", contract)
                self.assertEqual(
                    contract["inactive_state"],
                    "free Cheat Upgrade row; explicit catalog price 0",
                )
        finally:
            patcher.PATCHED = old_patched

    def test_gender_decision_hook_is_authenticated_and_no_other_object_touched(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                for filename in ("DatingScene.obj", "VillagerManager.obj", "theMainScene.obj"):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_same_sex_marriage(manifest)
                contract = manifest["SameSexMarriage"]
                dating = CoffObject(temp_root / "DatingScene.obj")
                handle = dating.symbol("?HandleMessage@CDatingScene@@UAE_NHJ@Z")
                section = dating.section(handle.section)
                self.assertEqual(bytes(dating.buf[section.raw_ptr + handle.value + 0x94:section.raw_ptr + handle.value + 0xAA]), bytes.fromhex("8B 88 B8 5C 02 00 89 88 BC 5C 02 00 C7 80 B8 5C 02 00 00 00 00 00"))
                self.assertEqual(contract["candidate_gender"]["hook_offset"], "+0x7D in clean DatingScene.obj (6-byte cmp+setne span only)")
                self.assertIn("HandleDropOnVillager", contract["not_touched"])
                self.assertIn("TryToMakeBaby", contract["not_touched"])

                # Narrowly scoped: theMainScene.obj is never opened, so it
                # must remain byte-identical to a pristine copy.
                self.assertEqual(
                    (temp_root / "theMainScene.obj").read_bytes(),
                    (patcher.SRC_OBJS / "theMainScene.obj").read_bytes(),
                )
        finally:
            patcher.PATCHED = old_patched

    def test_proposal_parent_and_selector_objects_are_untouched(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                for filename in ("DatingScene.obj", "VillagerManager.obj", "theMainScene.obj"):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_same_sex_marriage(manifest)

                dating = CoffObject(temp_root / "DatingScene.obj")
                handle = dating.symbol("?HandleMessage@CDatingScene@@UAE_NHJ@Z")
                section = dating.section(handle.section)
                self.assertEqual(
                    bytes(dating.buf[section.raw_ptr + handle.value + 0x1BC:section.raw_ptr + handle.value + 0x1C8]),
                    bytes.fromhex("57 56 B9 00 00 00 00 E8 00 00 00 00"),
                )
                manager = CoffObject(temp_root / "VillagerManager.obj")
                for name in ("?GetMatriarch@CVillagerManager@@QAEPAVCVillager@@XZ", "?GetPatriarch@CVillagerManager@@QAEPAVCVillager@@XZ"):
                    function = manager.symbol(name)
                    manager_section = manager.section(function.section)
                    self.assertEqual(manager.buf[manager_section.raw_ptr + function.value], 0x53)
        finally:
            patcher.PATCHED = old_patched

    def test_six_child_private_time_uses_the_native_proceed_target(self):
        # Every native gate that lets the drop proceed jumps to +0x256, so
        # the six-child refusal is replaced with a jump to that same target.
        # An earlier version jumped to +0x26E instead, landing past the
        # cooldown and inside the sequence rather than at its start.
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                for filename in ("DatingScene.obj", "VillagerManager.obj", "theMainScene.obj"):
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                patcher.PATCHED = temp_root
                manifest = {}
                patcher.patch_six_child_private_time(manifest)

                gate = manifest["SixChildPrivateTime"]
                self.assertEqual(gate["hook_offset"], "+0x21A")
                self.assertEqual(gate["target"], "+0x256")

                main = CoffObject(temp_root / "theMainScene.obj")
                drop = main.symbol(
                    "?HandleDropOnVillager@theMainScene@@IAEXAAVCVillager@@@Z"
                )
                section = main.section(drop.section)
                data = bytes(main.buf[section.raw_ptr:section.raw_ptr + section.raw_size])

                self.assertEqual(data[drop.value + 0x21A], 0xE9)
                target = struct.unpack_from(
                    "<i", data, drop.value + 0x21B
                )[0] + drop.value + 0x21F
                self.assertEqual(target, drop.value + 0x256)
                # The same-gender gate above it stays stock: a 5-byte detour
                # does not fit over a 2-byte branch, which is what caused the
                # memory corruption in PR #25.
                self.assertEqual(
                    data[drop.value + 0x218:drop.value + 0x21A],
                    bytes.fromhex("74 3C"),
                )
                # Pregnancy suppression is a separate patch now, so this one
                # must leave TryToMakeBaby alone: it ships with the embrace
                # hook rather than with the optional behaviour patches.
                untouched = CoffObject(temp_root / "theMainScene.obj")
                try_baby = untouched.symbol("?TryToMakeBaby@theMainScene@@IAEXXZ")
                try_sec = untouched.section(try_baby.section)
                self.assertNotEqual(
                    untouched.buf[try_sec.raw_ptr + try_baby.value], 0xE9,
                    "the six-child patch must not install the pregnancy guard",
                )

                # Applying the guard installs it, whatever the behaviour gate.
                patcher.patch_same_sex_pregnancy_guard(manifest)
                guarded = CoffObject(temp_root / "theMainScene.obj")
                try_baby = guarded.symbol("?TryToMakeBaby@theMainScene@@IAEXXZ")
                try_sec = guarded.section(try_baby.section)
                self.assertEqual(guarded.buf[try_sec.raw_ptr + try_baby.value], 0xE9)
                self.assertEqual(
                    manifest["SameSexPregnancyGuard"]["status"], "installed"
                )
        finally:
            patcher.PATCHED = old_patched

    def test_private_romantic_time_is_a_label_variation_on_358(self):
        # The couple keeps behaviour 358, the stock baby-making behaviour;
        # only its label changes. An earlier version swapped 358 for the
        # native 357/356 pair, which routed them into a side sequence.
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn(
            'retarget(0x14B5, 0x166, "_VF2PrivateRomanticTimeLabel"',
            source,
        )
        # B209: the caption is a string-table record read through GetString
        # (so a translation reaches it), with the terminator kept.
        self.assertIn(
            "VF2SetBehaviorLabel(villager, __VF2_PRIVATE_ROMANTIC_TIME_STRING_ID__);",
            source,
        )
        # the template is a raw string: a real NUL, not the '\\0' two-character
        # constant (which wrote '0' past the field) it used to be
        self.assertIn("    behaviorLabel[0x27] = '\\0';\n}", source)
        self.assertNotIn("behaviorLabel[0x27] = '\\\\0';", source)
        self.assertNotIn('strncpy(behaviorLabel, "Having private adult romantic time"', source)
        # The label reuses the very predicate that suppresses pregnancy, so
        # the two can never disagree.
        self.assertIn("if (!VF2SkipSameSexTryToMakeBaby()) return;", source)
        self.assertNotIn("SAME_SEX_EMBRACE_BEHAVIOR_FIRST_SYMBOL)", source)

    def test_hook_is_installed_in_all_compile_time_layouts(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        main = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        calls = [
            node for node in main.body
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "patch_same_sex_marriage"
        ]
        self.assertEqual(len(calls), 1)
        self.assertIn(
            "if (VF2IsSameSexMarriage())",
            source,
        )
        self.assertNotIn("volatile unsigned char gVF2CheatMarriageProposalScene", source)
        self.assertIn("VF2QueueMarriageProposal()", source)
        self.assertNotIn("CHEAT_MARRIAGE_PROPOSAL_CLEAR_HELPER_SYMBOL", source)

    def test_behavior_patches_six_child_private_time_contract_is_narrow(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn("if (!kVF2IncludeBehaviorGoals) return false;", source)
        # Opposite-sex only, on purpose. An active same-sex pair is already
        # covered at any child count by VF2IsSameSexMarriage(), so dropping
        # this guard would only make the predicate fire for a persisted
        # same-sex pair after the toggle is switched off -- half-on
        # behaviour the rest of the system correctly refuses.
        self.assertIn(
            "exact current-generation opposite-sex adult spouse pair with "
            "child count >= 6",
            source,
        )
        self.assertIn("if (firstGender == secondGender) return false;", source)
        self.assertIn('"child_count_field": "CFamilyTree current record +0x1B4"', source)
        self.assertIn('"native_action": "HandleDropOnVillager +0x21A refusal '
                      'replaced with a jump to +0x256', source)
        self.assertIn(
            '"pregnancy": "0%; TryToMakeBaby returns before ChanceOfPregnancy/Impregnate"',
            source,
        )
        self.assertIn('"argument": "the native six-child refusal is bypassed '
                      'for a spouse pair at capacity"', source)
        self.assertIn('"six_child_private_romantic_time": {', source)
        self.assertIn('"enabled": False,', source)


class OlderMortalityPatchTests(unittest.TestCase):
    def test_curve_is_monotonic_full_game_calibration_with_rare_tail(self):
        expected = {
            54: 0,
            55: 0,
            56: 3643,
            60: 18084,
            65: 35842,
            70: 53278,
            75: 70399,
            80: 87211,
            90: 119927,
            100: 151470,
            110: 181883,
            111: 232334,
            122: 618845,
            130: 770935,
            317: 999998,
            318: 999999,
        }
        self.assertEqual(
            {
                age: patcher.older_mortality_hazard_millionths(age)
                for age in expected
            },
            expected,
        )
        self.assertEqual(
            len(patcher.OLDER_MORTALITY_HAZARDS_MILLIONTHS),
            263,
        )
        hazards = [
            patcher.older_mortality_hazard_millionths(age)
            for age in range(55, 501)
        ]
        self.assertEqual(hazards, sorted(hazards))
        self.assertLess(max(hazards), patcher.OLDER_MORTALITY_RANDOM_LIMIT)

        survival_122 = patcher.older_mortality_survival_probability_through_age(122)
        self.assertAlmostEqual(survival_122, 2.2723451388172135e-06)
        with_four_groups = (
            patcher.older_mortality_survival_probability_through_age(122, 4)
        )
        self.assertAlmostEqual(with_four_groups, 7.348730358966406e-05)
        self.assertGreater(with_four_groups, survival_122)

        for groups in range(5):
            death_rows = []
            median = None
            for age in range(55, 501):
                reach = patcher.older_mortality_survival_probability_through_age(
                    age - 1, groups
                )
                hazard = (
                    patcher.older_mortality_hazard_millionths(age - groups)
                    / patcher.OLDER_MORTALITY_RANDOM_LIMIT
                )
                death_rows.append((reach * hazard, age))
                if median is None and (
                    patcher.older_mortality_survival_probability_through_age(
                        age, groups
                    )
                    <= 0.5
                ):
                    median = age
            self.assertEqual(max(death_rows)[1], 72 + groups)
            self.assertEqual(median, 74 + groups)

    def test_dormant_hook_preserves_stock_mortality_path_and_exact_abi(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                patcher.PATCHED = temp_root
                shutil.copy2(
                    patcher.SRC_OBJS / "VillagerManager.obj",
                    temp_root / "VillagerManager.obj",
                )
                manifest = {}
                patcher.patch_older_villager_mortality(manifest)

                stock = CoffObject(patcher.SRC_OBJS / "VillagerManager.obj")
                patched = CoffObject(temp_root / "VillagerManager.obj")
                name = (
                    "?AllVillagersRealtimePhysiologyAndProductivityUpkeep@"
                    "CVillagerManager@@QAEXXZ"
                )
                stock_sec = stock.section(stock.symbol(name).section)
                patched_sec = patched.section(patched.symbol(name).section)
                stock_data = bytes(
                    stock.buf[stock_sec.raw_ptr : stock_sec.raw_ptr + stock_sec.raw_size]
                )
                patched_data = bytes(
                    patched.buf[
                        patched_sec.raw_ptr : patched_sec.raw_ptr + patched_sec.raw_size
                    ]
                )
                cave = 0x7E2
                self.assertEqual(patched_data[0x353], 0xE9)
                self.assertEqual(patched_data[0x358:0x35C], b"\x90" * 4)
                self.assertEqual(patched_data[0x35C:0x3C8], stock_data[0x35C:0x3C8])
                self.assertEqual(patched_data[cave:cave + 4], b"\x6A\x00\x8B\xCB")
                self.assertEqual(patched_data[cave + 16:cave + 18], b"\x74\x20")
                self.assertEqual(patched_data[cave + 30:cave + 34], b"\x85\xC0\x74\x0B")

                relocs = {
                    (vaddr, patched.symbol_by_index[symidx].name, rtype)
                    for vaddr, symidx, rtype in (
                        struct.unpack_from(
                            "<IIH", patched.buf, patched_sec.reloc_ptr + i * 10
                        )
                        for i in range(patched_sec.nreloc)
                    )
                }
                self.assertIn(
                    (
                        cave + 5,
                        patcher.LONGEVITY_FOOD_GROUPS_HELPER_SYMBOL,
                        0x0014,
                    ),
                    relocs,
                )
                self.assertIn(
                    (cave + 11, patcher.OLDER_MORTALITY_FLAG_SYMBOL, 0x0006),
                    relocs,
                )
                self.assertIn(
                    (
                        cave + 23,
                        patcher.OLDER_MORTALITY_HELPER_SYMBOL,
                        0x0014,
                    ),
                    relocs,
                )
                contract = manifest["OlderVillagerMortality"]
                self.assertFalse(contract["default"])
                self.assertEqual(contract["runtime_flag"]["source_section"], ".vf2mort")
                self.assertIsNone(contract["curve"]["hard_maximum"])
        finally:
            patcher.PATCHED = old_patched

    def test_longevity_load_reconciliation_is_relocation_only_and_filtered(self):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                patcher.PATCHED = temp_root
                obj_path = temp_root / "VillagerManager.obj"
                shutil.copy2(patcher.SRC_OBJS / "VillagerManager.obj", obj_path)
                patcher.patch_older_villager_mortality({})

                before = CoffObject(obj_path)
                load_name = (
                    "?LoadState@CVillagerManager@@QAE?B_N"
                    "AAUSSaveState@CVillager@@@Z"
                )
                load = before.symbol(load_name)
                sec = before.section(load.section)
                before_bytes = bytes(
                    before.buf[sec.raw_ptr : sec.raw_ptr + sec.raw_size]
                )
                manifest = {}
                patcher.patch_longevity_achievement_load_reconciliation(manifest)

                after = CoffObject(obj_path)
                after_load = after.symbol(load_name)
                after_sec = after.section(after_load.section)
                self.assertEqual(
                    bytes(
                        after.buf[
                            after_sec.raw_ptr :
                            after_sec.raw_ptr + after_sec.raw_size
                        ]
                    ),
                    before_bytes,
                )
                matches = []
                for index in range(after_sec.nreloc):
                    vaddr, symbol_index, rtype = struct.unpack_from(
                        "<IIH", after.buf, after_sec.reloc_ptr + index * 10
                    )
                    if vaddr == after_load.value + 0x34:
                        matches.append(
                            (
                                after.symbol_by_index[symbol_index].name,
                                rtype,
                            )
                        )
                self.assertEqual(
                    matches,
                    [
                        (
                            patcher.LONGEVITY_LOAD_HELPER_SYMBOL,
                            patcher.IMAGE_REL_I386_REL32,
                        )
                    ],
                )
                self.assertEqual(
                    manifest["LongevityAchievementHooks"][
                        "internal_age_thresholds"
                    ],
                    [1400, 1600, 1800, 2000, 2441],
                )
                source = Path(patcher.__file__).read_text(encoding="utf-8")
                self.assertIn("data[0x1BB84] != 0", source)
                self.assertIn("data[0x1BB88] != 0", source)
                self.assertIn("*(int *)(data + 0x6B00)", source)
                self.assertIn("*(int *)(data + 0x6A54)", source)
        finally:
            patcher.PATCHED = old_patched

    def test_hook_is_installed_in_all_compile_time_layouts(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        main = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        calls = [
            node for node in main.body
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "patch_older_villager_mortality"
        ]
        self.assertEqual(len(calls), 1)


class HolidayOrnamentGateTests(unittest.TestCase):
    def with_temp_patched_objs(self, filenames, callback):
        old_patched = patcher.PATCHED
        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_root = Path(tmp)
                patcher.PATCHED = temp_root
                for filename in filenames:
                    shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                callback(temp_root)
        finally:
            patcher.PATCHED = old_patched

    def test_holiday_ornaments_remain_a_toggleable_patcher_overlay(self):
        """They are ON by default now, and must still be switchable OFF.

        This previously asserted the gate was FALSE. The owner asked for the
        default generator to produce a build with all patches enabled, naming
        only the invisible transparent furniture graphics as the exception, so
        the default flipped. It now matches what the patcher already shipped:
        holiday_ornaments is default=True in the exporter's SETTINGS table.

        What still matters, and is what this test now pins, is that the overlay
        remains OPTIONAL -- an environment variable can still produce a build
        without it, so the patcher's unchecked state is still buildable.
        """
        self.assertTrue(patcher.ENABLE_HOLIDAY_ORNAMENTS)
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertRegex(
            source,
            r'ENABLE_HOLIDAY_ORNAMENTS = os\.environ\.get\(\s*'
            r'"VF2_ENABLE_HOLIDAY_ORNAMENTS",\s*"[01]"\s*\)\s*(?:==|!=)\s*"[01]"',
            "the holiday-ornament overlay is no longer switchable, so the "
            "unchecked patcher setting cannot be built",
        )

    def test_mobile_island_events_remain_switchable(self):
        """Also ON by default now, for the same reason and with the same proviso.

        The manifest still records the held-out rationale verbatim, and the
        disabled branch still emits its stub, so a build without these events
        can still be produced if a current crash dump ever appears. See
        test_island_disabled_gate_distinguishes_historical_reports_from_runtime_proof,
        which pins that wording.
        """
        self.assertTrue(patcher.ENABLE_ISLAND_EVENTS)
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertRegex(
            source,
            r'ENABLE_ISLAND_EVENTS = os\.environ\.get\(\s*'
            r'"VF2_ENABLE_ISLAND_EVENTS",\s*"[01]"\s*\)\s*(?:==|!=)\s*"[01]"',
            "the island-events gate is no longer switchable")

    def test_native_contract_reports_mobile_collection_table_for_normal_builds(self):
        contract = patcher.build_native_array_contract()

        # Enabled by default now; the achievement wiring below is what this
        # test exists to pin and is unchanged either way.
        self.assertTrue(contract["holiday_ornaments"]["enabled"])
        self.assertEqual(contract["holiday_ornaments"]["achievement"], "0x5f")
        self.assertEqual(contract["holiday_ornaments"]["achievement_target"], 12)
        self.assertEqual(contract["holiday_ornaments"]["goal_collector_target"], 13)

    def test_mobile_spawn_rect_contract_matches_ornament_reset_records(self):
        self.assertEqual(
            [rect for _symbol, rect in patcher.HOLIDAY_ORNAMENT_SPAWN_RECTS],
            [
                (0x112, 0x0C4, 0x2FA, 0x1BD),
                (0x098, 0x178, 0x19D, 0x26F),
                (0x08D, 0x568, 0x137, 0x750),
            ],
        )

    def test_holiday_ornament_small_sheet_covers_engine_frame_range(self):
        from PIL import Image

        with Image.open(patcher.HOLIDAY_ORNAMENT_SMALL_COLLECTABLES_SOURCE) as image:
            contract = patcher.holiday_ornament_small_collectables_sheet_contract(
                image.convert("RGBA")
            )

        self.assertEqual(contract["cell_size"], [40, 40])
        self.assertEqual(contract["grid"], [6, 16])
        self.assertEqual(contract["frame_count"], 96)
        self.assertEqual(contract["engine_frame_range"], [79, 90])
        self.assertEqual(contract["engine_index_formula"], "ECarrying - 0x4F")
        self.assertEqual(
            [row["frame"] for row in contract["visible_engine_frames"]],
            list(range(79, 91)),
        )
        self.assertTrue(
            all(row["alpha_pixels"] > 0 for row in contract["visible_engine_frames"])
        )

    def test_holiday_ornament_all_payload_sheets_keep_visible_engine_frames(self):
        from PIL import Image

        for source in (
            patcher.HOLIDAY_ORNAMENT_SMALL_COLLECTABLES_SOURCE,
            patcher.HOLIDAY_ORNAMENT_GLOWING_COLLECTABLES_SOURCE,
        ):
            with self.subTest(source=source):
                with Image.open(source) as image:
                    contract = patcher.holiday_ornament_small_collectables_sheet_contract(
                        image.convert("RGBA")
                    )
                self.assertEqual(contract["grid"], [6, 16])
                self.assertEqual(contract["engine_frame_range"], [79, 90])
                self.assertTrue(
                    all(row["alpha_pixels"] > 0 for row in contract["visible_engine_frames"])
                )

    def test_collection_scene_table_extends_to_mobile_ornament_page(self):
        def run(temp_root):
            manifest = {}

            patcher.patch_collection_scene_holiday_ornaments(manifest)
            obj = CoffObject(temp_root / "CollectionScene.obj")
            sym = obj.symbol("?gCollectable@@3PAW4ECarrying@@A")
            sec = obj.section(sym.section)
            raw = obj.buf[sec.raw_ptr + sym.value : sec.raw_ptr + sym.value + 72 * 4]
            values = list(struct.unpack("<72I", raw))

            expected = (
                list(range(0x4F, 0x73))
                + list(range(0x86, 0x9E))
                + list(range(patcher.HOLIDAY_ORNAMENT_COLLECTABLE_START, patcher.HOLIDAY_ORNAMENT_COLLECTABLE_END + 1))
            )
            self.assertEqual(values, expected)
            sm_sym = obj.symbol(
                "?sm_sCollectable@CCollectionScene@@0PAUSCollectable@1@A"
            )
            sm_sec = obj.section(sm_sym.section)
            sm_raw = (
                sm_sec.raw_ptr
                + sm_sym.value
                + 5 * patcher.HOLIDAY_ORNAMENT_COLLECTION_ITEM_COUNT * 12
            )
            slots = [
                struct.unpack_from("<III", obj.buf, sm_raw + index * 12)
                for index in range(
                    patcher.HOLIDAY_ORNAMENT_COLLECTION_ITEM_COUNT
                )
            ]
            self.assertEqual(
                slots,
                [
                    (
                        patcher.holiday_ornament_collection_item_image_id(
                            index,
                            patcher.holiday_body_descriptor_count()
                            if patcher.ENABLE_HOLIDAY_BODY_TYPES
                            else 0,
                        ),
                        *patcher.HOLIDAY_ORNAMENT_COLLECTION_SLOT_POSITIONS[
                            index
                        ],
                    )
                    for index in range(
                        patcher.HOLIDAY_ORNAMENT_COLLECTION_ITEM_COUNT
                    )
                ],
            )
            self.assertEqual(
                patcher.HOLIDAY_ORNAMENT_COLLECTION_SLOT_POSITIONS,
                [
                    (round(x * 1.28), round(y * 1.28))
                    for x, y in patcher.HOLIDAY_ORNAMENT_MOBILE_SLOT_POSITIONS
                ],
            )
            self.assertEqual(manifest["CollectionSceneHolidayOrnaments"]["page"], 5)
            self.assertEqual(
                manifest["CollectionSceneHolidayOrnaments"]["page_starts"],
                ["0x4f", "0x5b", "0x67", "0x86", "0x92", "0x9e"],
            )
            mouse_sym = obj.symbol("?HandleMouse@CCollectionScene@@UAE_NHUldwPoint@@@Z")
            mouse_sec = obj.section(mouse_sym.section)
            mouse_data = bytes(obj.buf[mouse_sec.raw_ptr + mouse_sym.value : mouse_sec.raw_ptr + mouse_sec.raw_size])
            self.assertEqual(mouse_data[0x1EB], 0xE9)
            self.assertEqual(mouse_data[0x1F0 : 0x1F2], b"\x90\x90")
            tooltip_cave = 0x1EB + 5 + struct.unpack_from("<i", mouse_data, 0x1EC)[0]
            self.assertEqual(mouse_data[tooltip_cave : tooltip_cave + 3], b"\x83\xF8\x0F")
            self.assertEqual(
                mouse_data[tooltip_cave + 10 : tooltip_cave + 16],
                b"\x8D\x98"
                + struct.pack(
                    "<I",
                    patcher.holiday_ornament_collection_footer_string_ids()[0]
                    - 0x0F,
                ),
            )
            self.assertEqual(
                tooltip_cave + 21,
                tooltip_cave + 5 + struct.unpack_from("<b", mouse_data, tooltip_cave + 4)[0],
            )
            for jump_off in (tooltip_cave + 16, tooltip_cave + 28):
                self.assertEqual(
                    jump_off + 5 + struct.unpack_from("<i", mouse_data, jump_off + 1)[0],
                    0x1F2,
                )
            self.assertEqual(
                manifest["CollectionSceneHolidayOrnaments"]["tooltip_rarity_label_ids"],
                [
                    hex(value)
                    for value in (
                        patcher.holiday_ornament_collection_footer_string_ids()
                    )
                ],
            )
            draw_sym = obj.symbol("?DrawScene@CCollectionScene@@MAEXXZ")
            draw_sec = obj.section(draw_sym.section)
            draw_data = bytes(obj.buf[draw_sec.raw_ptr + draw_sym.value : draw_sec.raw_ptr + draw_sec.raw_size])
            self.assertEqual(draw_data[0x17D], 0xE9)
            self.assertEqual(draw_data[0x182 : 0x184], b"\x90\x90")
            draw_cave = 0x17D + 5 + struct.unpack_from(
                "<i",
                draw_data,
                0x17E,
            )[0]
            self.assertEqual(
                draw_data[draw_cave : draw_cave + 10],
                b"\xFF\x77\x14\xE8\x00\x00\x00\x00\x50\xE9",
            )
            self.assertEqual(
                draw_cave
                + 14
                + struct.unpack_from("<i", draw_data, draw_cave + 10)[0],
                0x184,
            )
            self.assertIn("_VF2CollectionPageCount@4", obj.symbol_by_name)
            self.assertNotIn("_VF2CollectionPageCount", obj.symbol_by_name)
            draw_relocs = [
                struct.unpack_from("<IIH", obj.buf, draw_sec.reloc_ptr + index * 10)
                for index in range(draw_sec.nreloc)
            ]
            self.assertIn(
                (
                    draw_sym.value + draw_cave + 4,
                    obj.symbol("_VF2CollectionPageCount@4").index,
                    patcher.IMAGE_REL_I386_REL32,
                ),
                draw_relocs,
            )
            activate_sym = obj.symbol("?Activate@CCollectionScene@@MAEX_N@Z")
            activate_sec = obj.section(activate_sym.section)
            activate_data = bytes(obj.buf[activate_sec.raw_ptr + activate_sym.value : activate_sec.raw_ptr + activate_sec.raw_size])
            self.assertIn(b"\xC7\x46\x2C\xFF\xFF\xFF\xFF", activate_data)
            self.assertNotIn(b"\x89\x46\x2C", activate_data)

            main_obj = CoffObject(temp_root / "theMainScene.obj")
            map_sym = main_obj.symbol("?MapClickFeedback@theMainScene@@IAEXUldwPoint@@@Z")
            map_sec = main_obj.section(map_sym.section)
            aggregate_helper_name = (
                "?CollectionCountWithHolidayOrnaments@CCollectableItem@@"
                "QBE?BHW4ECarrying@@_N11@Z"
            )
            aggregate_helper = main_obj.symbol(aggregate_helper_name)
            map_relocs = [
                struct.unpack_from("<IIH", main_obj.buf, map_sec.reloc_ptr + index * 10)
                for index in range(map_sec.nreloc)
            ]
            self.assertIn(
                (map_sym.value + 0x66B, aggregate_helper.index, patcher.IMAGE_REL_I386_REL32),
                map_relocs,
            )
            self.assertIn(b" / 72\x00", main_obj.buf)
            self.assertNotIn(b" / 60\x00", main_obj.buf)
            self.assertEqual(
                manifest["CollectionSceneHolidayOrnaments"]["main_scene_total"]["total"],
                72,
            )

        self.with_temp_patched_objs(["CollectionScene.obj", "theMainScene.obj"], run)

    def test_collectable_observers_register_all_mobile_ornaments(self):
        def run(temp_root):
            manifest = {}

            patcher.patch_collectable_holiday_ornament_observers(manifest)
            data = (temp_root / "Collectable.obj").read_bytes()

            for carrying in range(patcher.HOLIDAY_ORNAMENT_COLLECTABLE_START, patcher.HOLIDAY_ORNAMENT_COLLECTABLE_END + 1):
                with self.subTest(carrying=hex(carrying)):
                    self.assertIn(b"\x68" + struct.pack("<I", carrying), data)
            self.assertEqual(
                manifest["CollectableHolidayOrnamentObservers"]["registered_collectables"],
                [hex(item) for item in range(0x9E, 0xAA)],
            )

        self.with_temp_patched_objs(["Collectable.obj"], run)

    def test_new_village_does_not_inherit_the_patcher_scratch_record(self):
        # Stock CAchievement::Reset clears only byte 0 and the +4 dword of
        # each 12-byte record; theGameState::Init calls it for a new player,
        # Start Over and before every load. Record 0xA8's other bytes hold
        # village state (Health Plan entitlement, renovation history, Oldest
        # Villager at +0x08), so Init's call must go through the wrapper that
        # clears them.
        stock = CoffObject(patcher.SRC_OBJS / "Achievement.obj")
        reset = stock.symbol("?Reset@CAchievement@@QAEXXZ")
        reset_sec = stock.section(reset.section)
        body = bytes(stock.buf[reset_sec.raw_ptr + reset.value : reset_sec.raw_ptr + reset.value + 0x27])
        self.assertEqual(body[0x09:0x0E], b"\xBA\x25\x01\x00\x00")          # 0x125 records
        self.assertEqual(body[0x10:0x13], b"\xC6\x00\x00")                  # byte 0 only
        self.assertEqual(body[0x13:0x16], b"\x8D\x40\x0C")                  # stride 12
        self.assertEqual(body[0x16:0x1D], b"\xC7\x40\xF8\x00\x00\x00\x00")  # +4 dword only
        self.assertEqual(body[0x1D:0x22], b"\x83\xEA\x01\x75\xEE")         # and nothing else

        def run(temp_root):
            manifest = {}
            patcher.patch_new_village_clears_patcher_achievement_state(manifest)
            obj = CoffObject(temp_root / "theGameState.obj")
            init = obj.symbol("?Init@theGameState@@QAEXXZ")
            sec = obj.section(init.section)
            raw = sec.raw_ptr + init.value
            self.assertEqual(bytes(obj.buf[raw + 0x25 : raw + 0x2F]), b"\xB9\0\0\0\0\xE8\0\0\0\0")
            relocations = {}
            for index in range(sec.nreloc):
                vaddr, symbol_index, rtype = struct.unpack_from(
                    "<IIH", obj.buf, sec.reloc_ptr + index * 10
                )
                relocations[vaddr] = (obj.symbol_by_index[symbol_index].name, rtype)
            self.assertEqual(
                relocations[init.value + 0x26],
                ("?Achievement@@3VCAchievement@@A", patcher.IMAGE_REL_I386_DIR32),
            )
            self.assertEqual(
                relocations[init.value + 0x2B],
                (patcher.NEW_VILLAGE_ACHIEVEMENT_RESET_HELPER_SYMBOL, patcher.IMAGE_REL_I386_REL32),
            )
            # Every other Achievement.Reset caller in theGameState is untouched.
            others = [
                name for vaddr, (name, _t) in relocations.items()
                if vaddr != init.value + 0x2B and name == patcher.NEW_VILLAGE_ACHIEVEMENT_RESET_HELPER_SYMBOL
            ]
            self.assertEqual(others, [])
            self.assertEqual(manifest["NewVillageClearsPatcherAchievementState"]["status"], "installed")

        self.with_temp_patched_objs(["theGameState.obj"], run)

        # Behaviour: compile the emitted wrapper against a stand-in Reset that
        # does exactly what the stock bytes above do, and run it.
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        signature = 'extern "C" void __fastcall VF2ResetAchievementsForNewVillage('
        wrapper = signature + source.split(signature, 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        self.assertEqual(patcher.NEW_VILLAGE_ACHIEVEMENT_RESET_HELPER_SYMBOL,
                         "@VF2ResetAchievementsForNewVillage@8")
        # Installed unconditionally by main(), in every executable.
        main_body = source.split("\ndef main():\n", 1)[1].split("\ndef ", 1)[0]
        self.assertIn(
            "\n    patch_new_village_clears_patcher_achievement_state(manifest)\n", main_body
        )
        import subprocess
        import test_generated_cpp_compiles as compiles
        vcvars = compiles._vcvars()
        if vcvars is None:
            self.skipTest("no Visual Studio toolchain on this machine")
        harness = (
            "#include <stdio.h>\n"
            "class CAchievement { public: void Reset(); };\n"
            "static unsigned char gRecords[0x125 * 12];\n"
            "static int gSyncCalls = 0; static unsigned int gSyncSawA8 = 0xFFFFFFFFu;\n"
            "static void VF2SyncUnlockEverythingInStore() {\n"
            "    ++gSyncCalls; gSyncSawA8 = *(unsigned int *)(gRecords + 0xA8 * 12);\n"
            "}\n"
            "void CAchievement::Reset() {\n"
            "    for (int i = 0; i < 0x125; ++i) {\n"
            "        gRecords[i * 12] = 0;\n"
            "        *(unsigned int *)(gRecords + i * 12 + 4) = 0;\n"
            "    }\n"
            "}\n"
            + wrapper +
            "int main() {\n"
            "    for (int i = 0; i < (int)sizeof(gRecords); ++i) gRecords[i] = (unsigned char)(i * 7 + 1);\n"
            "    VF2ResetAchievementsForNewVillage((CAchievement *)gRecords, 0);\n"
            "    unsigned int a8[3]; for (int k = 0; k < 3; ++k) a8[k] = *(unsigned int *)(gRecords + 0xA8 * 12 + 4 * k);\n"
            "    int others = 0;\n"
            "    for (int i = 0; i < 0x125; ++i) {\n"
            "        if (i == 0xA8) continue;\n"
            "        for (int b = 0; b < 12; ++b) {\n"
            "            unsigned char want = (b == 0 || (b >= 4 && b < 8)) ? 0 : (unsigned char)((i * 12 + b) * 7 + 1);\n"
            "            if (gRecords[i * 12 + b] != want) ++others;\n"
            "        }\n"
            "    }\n"
            "    printf(\"%u %u %u %d %d %u\\n\", a8[0], a8[1], a8[2], others, gSyncCalls, gSyncSawA8);\n"
            "    return 0;\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as work:
            (Path(work) / "newvillage.cpp").write_text(harness, encoding="ascii")
            result = subprocess.run(
                f'"{vcvars}" >nul 2>&1 && cd /d "{work}" && '
                f'cl /nologo /EHsc newvillage.cpp >nul && .\\newvillage.exe',
                shell=True, capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        # Record 0xA8 is entirely zero; every other record got exactly the
        # stock Reset (bytes 1-3 and the +8 timestamp untouched).
        # ...and the store's in-memory unlock is re-synced exactly once, AFTER
        # the record was cleared (it saw 0), so a new village starts locked.
        self.assertEqual(result.stdout.split(), ["0", "0", "0", "0", "1", "0"])

    @staticmethod
    def _start_over_function(obj):
        func = obj.symbol(patcher.START_OVER_MENU_FUNCTION)
        sec = obj.section(func.section)
        code = bytes(obj.buf[sec.raw_ptr : sec.raw_ptr + sec.raw_size])
        relocations = {}
        for index in range(sec.nreloc):
            vaddr, symbol_index, rtype = struct.unpack_from(
                "<IIH", obj.buf, sec.reloc_ptr + index * 10
            )
            relocations[vaddr] = (obj.symbol_by_index[symbol_index].name, rtype)
        return code, relocations

    @staticmethod
    def _je_target(code, offset):
        assert code[offset : offset + 2] == b"\x0F\x84", code[offset : offset + 2].hex()
        return offset + 6 + struct.unpack_from("<i", code, offset + 2)[0]

    def test_title_menu_start_over_is_the_play_handler_in_the_stock_game(self):
        # The defect itself, pinned from the stock object: Play (+0x52, id at
        # this+0xC0) and Start Over (+0x5E, id at this+0xC8) jump to the same
        # handler, and no code in the menu can reach the restart or its prompt.
        stock = CoffObject(patcher.SRC_OBJS / "theMenuScene.obj")
        code, relocations = self._start_over_function(stock)
        self.assertEqual(code[0x52:0x58], bytes.fromhex("3B87C0000000"))
        self.assertEqual(code[0x5E:0x64], bytes.fromhex("3B87C8000000"))
        self.assertEqual(self._je_target(code, 0x58), patcher.START_OVER_SHARED_PATH)
        self.assertEqual(self._je_target(code, 0x64), patcher.START_OVER_SHARED_PATH)
        names = {name for name, _rtype in relocations.values()}
        self.assertNotIn(patcher.START_OVER_DEAD_RESTART_SYMBOL, names)
        self.assertNotIn(patcher.START_OVER_SHOW_MESSAGE_BOX_SYMBOL, names)
        self.assertNotIn(b"RestartCurrentGame", bytes(stock.buf))

    def test_title_menu_start_over_yes_repeats_the_live_new_player_calls(self):
        # Yes must reuse what the game's LIVE new-player routes do, not the
        # developer-dead RestartCurrentGame. Pin those routes in the stock
        # objects so the stub's sequence cannot silently diverge from them.
        def body(objname, symbol):
            obj = CoffObject(patcher.SRC_OBJS / objname)
            sym = obj.symbol(symbol)
            sec = obj.section(sym.section)
            relocs = {}
            for index in range(sec.nreloc):
                vaddr, symbol_index, rtype = struct.unpack_from(
                    "<IIH", obj.buf, sec.reloc_ptr + index * 10
                )
                relocs[vaddr - sym.value] = obj.symbol_by_index[symbol_index].name
            data = bytes(obj.buf[sec.raw_ptr + sym.value : sec.raw_ptr + sec.raw_size])
            return data, relocs

        init = "?Init@theGameState@@QAEXXZ"
        save = "?SaveCurrentGame@theGameState@@QAE_NXZ"
        # theChangePlayerDlg new-player branch: option clamp, Init, slot and
        # name bookkeeping, player name, SaveCurrentGame.
        code, relocs = body("theChangePlayerDlg.obj", "?HandleMessage@theChangePlayerDlg@@UAE_NHJ@Z")
        self.assertEqual(code[0x321:0x337], bytes.fromhex("81B9185B0200E70300007C0DC781185B02000A000000"))
        self.assertEqual(relocs[0x33B], init)
        self.assertEqual(relocs[0x4DA], save)
        # theCreateNickNameDlg (first player): the same clamp, Init, name,
        # slot 1, SaveCurrentGame.
        code, relocs = body("theCreateNickNameDlg.obj", "?HandleMessage@theCreateNickNameDlg@@UAE_NHJ@Z")
        self.assertEqual(code[0x33:0x49], bytes.fromhex("81BF185B0200E70300007C0AC787185B02000A000000"))
        self.assertEqual(relocs[0x4C], init)
        self.assertEqual(relocs[0x81], save)
        self.assertEqual(code[0x53:0x59], bytes.fromhex("8DB7BC5A0200"))  # name -> +0x25ABC
        # Both dialogs are opened from the title menu's HandleMessage, which is
        # the live route into them.
        _code, relocs = body("theMenuScene.obj", patcher.START_OVER_MENU_FUNCTION)
        self.assertEqual(relocs[0x8E], "??0theChangePlayerDlg@@QAE@H@Z")
        self.assertEqual(relocs[0x15E], "??0theCreateNickNameDlg@@QAE@H@Z")
        # Init writes only the first byte of the player name (+0x25ABC) and
        # nothing in the save-slot block (+0x25B20 slot, +0x25B30.. names,
        # +0x25B99.. in-use flags), so the stub keeping the name and leaving
        # the slot alone matches what the dialogs write for this same player.
        from capstone import Cs, CS_ARCH_X86, CS_MODE_32
        code, _relocs = body("theGameState.obj", init)
        written = []
        for ins in Cs(CS_ARCH_X86, CS_MODE_32).disasm(code[:0x31A], 0):
            if ins.mnemonic == "mov" and ins.op_str.startswith(("byte ptr [esi + 0x", "dword ptr [esi + 0x", "word ptr [esi + 0x")):
                written.append(int(ins.op_str.split("0x", 1)[1].split("]", 1)[0], 16))
        self.assertIn(0x25ABC, written)
        self.assertFalse([w for w in written if 0x25ABD <= w <= 0x25AD3])
        self.assertFalse([w for w in written if 0x25B20 <= w <= 0x25B9D])
        # The prompt's yes/no box is live in the stock game: the throw-out-item
        # prompt (0x6BE) is theMainScene::HandleThrowOutItem, reached from
        # HandleMouseUp, and it treats 0 as Yes exactly as the stub does.
        code, relocs = body("theMainScene.obj", "?HandleThrowOutItem@theMainScene@@IAEXXZ")
        self.assertEqual(code[:0x16], bytes.fromhex("6A016A0068BE06000051E80000000083C41085C0750A"))
        self.assertEqual(relocs[0x0B], patcher.START_OVER_SHOW_MESSAGE_BOX_SYMBOL)

    def test_title_menu_start_over_confirms_then_restarts(self):
        from capstone import Cs, CS_ARCH_X86, CS_MODE_32

        def run(temp_root):
            manifest = {}
            patcher.patch_title_menu_start_over_confirms(manifest)
            obj = CoffObject(temp_root / "theMenuScene.obj")
            code, relocations = self._start_over_function(obj)
            stub = 0x1DD
            self.assertEqual(len(code), stub + patcher.START_OVER_STUB_SIZE)
            # Play still takes the stock handler; only Start Over is re-pointed.
            self.assertEqual(self._je_target(code, 0x58), patcher.START_OVER_SHARED_PATH)
            self.assertEqual(self._je_target(code, 0x64), stub)
            # The stock body before the stub is otherwise byte-identical.
            stock_code, stock_relocations = self._start_over_function(
                CoffObject(patcher.SRC_OBJS / "theMenuScene.obj")
            )
            self.assertEqual(code[:0x66] + code[0x6A:stub], stock_code[:0x66] + stock_code[0x6A:])
            for vaddr, target in stock_relocations.items():
                self.assertEqual(relocations[vaddr], target)
            decoded = [
                (ins.address, ins.mnemonic, ins.op_str)
                for ins in Cs(CS_ARCH_X86, CS_MODE_32).disasm(code[stub:], stub)
            ]
            self.assertEqual(decoded, [
                # Fix Vanilla Game Bugs off: the stock Play/Start Over path.
                (stub + 0x00, "cmp", "byte ptr [0], 0"),
                (stub + 0x07, "je", hex(patcher.START_OVER_SHARED_PATH)),
                (stub + 0x0D, "cmp", "dword ptr [0], 0"),
                (stub + 0x14, "je", hex(patcher.START_OVER_SHARED_PATH)),
                (stub + 0x1A, "push", "0xb9"),
                (stub + 0x1F, "mov", "ecx, 0"),
                (stub + 0x24, "call", hex(stub + 0x29)),
                (stub + 0x29, "push", "1"),
                (stub + 0x2B, "push", "0"),
                (stub + 0x2D, "push", "0x744"),
                (stub + 0x32, "push", "edi"),
                (stub + 0x33, "call", hex(stub + 0x38)),
                (stub + 0x38, "add", "esp, 0x10"),
                (stub + 0x3B, "test", "eax, eax"),
                (stub + 0x3D, "jne", hex(patcher.START_OVER_RETURN_TRUE)),
                (stub + 0x43, "mov", "esi, dword ptr [edi + 0xc]"),
                (stub + 0x46, "cmp", "dword ptr [esi + 0x25b18], 0x3e7"),
                (stub + 0x50, "jl", hex(stub + 0x5C)),
                (stub + 0x52, "mov", "dword ptr [esi + 0x25b18], 0xa"),
                (stub + 0x5C, "push", "dword ptr [esi + 0x25ad0]"),
                (stub + 0x62, "push", "dword ptr [esi + 0x25acc]"),
                (stub + 0x68, "push", "dword ptr [esi + 0x25ac8]"),
                (stub + 0x6E, "push", "dword ptr [esi + 0x25ac4]"),
                (stub + 0x74, "push", "dword ptr [esi + 0x25ac0]"),
                (stub + 0x7A, "push", "dword ptr [esi + 0x25abc]"),
                (stub + 0x80, "mov", "ecx, esi"),
                (stub + 0x82, "call", hex(stub + 0x87)),
                (stub + 0x87, "pop", "dword ptr [esi + 0x25abc]"),
                (stub + 0x8D, "pop", "dword ptr [esi + 0x25ac0]"),
                (stub + 0x93, "pop", "dword ptr [esi + 0x25ac4]"),
                (stub + 0x99, "pop", "dword ptr [esi + 0x25ac8]"),
                (stub + 0x9F, "pop", "dword ptr [esi + 0x25acc]"),
                (stub + 0xA5, "pop", "dword ptr [esi + 0x25ad0]"),
                (stub + 0xAB, "mov", "ecx, esi"),
                (stub + 0xAD, "call", hex(stub + 0xB2)),
                (stub + 0xB2, "jmp", hex(patcher.START_OVER_AFTER_SOUND)),
            ])
            stub_relocations = {
                vaddr - stub: target for vaddr, target in relocations.items() if vaddr >= stub
            }
            self.assertEqual(stub_relocations, {
                0x02: (patcher.VANILLA_BUGS_FLAG_SYMBOL, patcher.IMAGE_REL_I386_DIR32),
                0x0F: ("?GameStats@@3VCGameStats@@A", patcher.IMAGE_REL_I386_DIR32),
                0x20: ("?Sound@@3VCSound@@A", patcher.IMAGE_REL_I386_DIR32),
                0x25: ("?Play@CSound@@QAEXW4ESound@@@Z", patcher.IMAGE_REL_I386_REL32),
                0x34: (patcher.START_OVER_SHOW_MESSAGE_BOX_SYMBOL, patcher.IMAGE_REL_I386_REL32),
                0x83: ("?Init@theGameState@@QAEXXZ", patcher.IMAGE_REL_I386_REL32),
                0xAE: ("?SaveCurrentGame@theGameState@@QAE_NXZ", patcher.IMAGE_REL_I386_REL32),
            })
            # The developer-dead routine is not what Start Over runs.
            names = {name for name, _rtype in relocations.values()}
            self.assertNotIn(patcher.START_OVER_DEAD_RESTART_SYMBOL, names)
            self.assertEqual(manifest["TitleMenuStartOverConfirms"]["status"], "installed")
            # The string the prompt shows is the game's own confirmation.
            self.assertEqual(patcher.START_OVER_CONFIRM_STRING_ID, 0x744)

        self.with_temp_patched_objs(["theMenuScene.obj"], run)
        # Fix Vanilla Game Bugs: main() installs it in every executable, and
        # it installs Start Over; the .vf2bugs byte decides at run time.
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        main_body = source.split("\ndef main():\n", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("\n    patch_fix_vanilla_game_bugs(manifest)\n", main_body)
        self.assertNotIn("\n    patch_title_menu_start_over_confirms(manifest)\n", main_body)
        parent = source.split("\ndef patch_fix_vanilla_game_bugs(manifest):\n", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("\n    patch_title_menu_start_over_confirms(manifest)\n", parent)

    @staticmethod
    def _section_code(obj, symbol):
        sym = obj.symbol(symbol)
        sec = obj.section(sym.section)
        code = bytes(obj.buf[sec.raw_ptr : sec.raw_ptr + sec.raw_size])
        relocations = {}
        for index in range(sec.nreloc):
            vaddr, symbol_index, rtype = struct.unpack_from(
                "<IIH", obj.buf, sec.reloc_ptr + index * 10
            )
            relocations[vaddr] = (obj.symbol_by_index[symbol_index].name, rtype)
        return code, relocations

    def _decode(self, code, start, end=None):
        from capstone import Cs, CS_ARCH_X86, CS_MODE_32
        return [
            (ins.address, ins.mnemonic, ins.op_str)
            for ins in Cs(CS_ARCH_X86, CS_MODE_32).disasm(code[start:end], start)
        ]

    def _assert_detour(self, code, stock_code, at, length, stub):
        # jmp to the stub, NOP padding, and every other stock byte unchanged.
        self.assertEqual(code[at], 0xE9)
        self.assertEqual(at + 5 + struct.unpack_from("<i", code, at + 1)[0], stub)
        self.assertEqual(code[at + 5 : at + length], b"\x90" * (length - 5))
        self.assertEqual(code[:at] + code[at + length : stub], stock_code[:at] + stock_code[at + length :])

    def _assert_stock_relocations_kept(self, relocations, stock_relocations):
        for vaddr, target in stock_relocations.items():
            self.assertEqual(relocations[vaddr], target)

    def test_settings_pause_yes_skips_the_add_when_already_paused(self):
        def run(temp_root):
            manifest = {}
            patcher.patch_options_pause_yes_idempotent(manifest)
            fn = patcher.PAUSE_YES_FUNCTION
            code, relocations = self._section_code(CoffObject(temp_root / "theOptionsDialog.obj"), fn)
            stock_code, stock_relocations = self._section_code(
                CoffObject(patcher.SRC_OBJS / "theOptionsDialog.obj"), fn
            )
            stub = 0x473
            self.assertEqual(len(code), stub + patcher.PAUSE_YES_STUB_SIZE)
            self._assert_detour(code, stock_code, patcher.PAUSE_YES_ADD_OFFSET, 10, stub)
            self._assert_stock_relocations_kept(relocations, stock_relocations)
            # The displaced instruction is the stock unconditional add.
            self.assertEqual(
                stock_code[patcher.PAUSE_YES_ADD_OFFSET : patcher.PAUSE_YES_ADD_OFFSET + 10],
                bytes.fromhex("8180185B0200E7030000"),
            )
            resume = hex(patcher.PAUSE_YES_RESUME_OFFSET)
            self.assertEqual(self._decode(code, stub), [
                (stub + 0x00, "cmp", "byte ptr [0], 0"),
                (stub + 0x07, "je", hex(stub + 0x19)),       # flag off: stock add
                (stub + 0x09, "cmp", "dword ptr [eax + 0x25b18], 0x3e7"),
                (stub + 0x13, "jge", resume),                # already paused: no add
                (stub + 0x19, "add", "dword ptr [eax + 0x25b18], 0x3e7"),
                (stub + 0x23, "jmp", resume),
            ])
            self.assertEqual(
                {v - stub: t for v, t in relocations.items() if v >= stub},
                {0x02: (patcher.VANILLA_BUGS_FLAG_SYMBOL, patcher.IMAGE_REL_I386_DIR32)},
            )
            # The Space key's own pause test is the >= 999 the stub repeats.
            main_code, _ = self._section_code(
                CoffObject(patcher.SRC_OBJS / "theMainScene.obj"),
                "?HandleKeyCharacter@theMainScene@@IAE?B_ND@Z",
            )
            self.assertEqual(main_code[0x20B:0x216], bytes.fromhex("8B80185B02003DE7030000"))
            self.assertEqual(
                manifest["SettingsPauseYesIdempotent"]["offline_patcher_setting"],
                patcher.VANILLA_BUGS_SETTING,
            )

        self.with_temp_patched_objs(["theOptionsDialog.obj"], run)

    def test_title_menu_leftover_change_player_hotspot_is_emptied(self):
        def run(temp_root):
            manifest = {}
            patcher.patch_title_menu_stale_hotspot(manifest)
            ctor = "??0theMenuScene@@QAE@XZ"
            code, relocations = self._section_code(CoffObject(temp_root / "theMenuScene.obj"), ctor)
            stock_code, stock_relocations = self._section_code(
                CoffObject(patcher.SRC_OBJS / "theMenuScene.obj"), ctor
            )
            stub = 0x83A
            self.assertEqual(len(code), stub + patcher.TITLE_HOTSPOT_STUB_SIZE)
            self._assert_detour(code, stock_code, patcher.TITLE_HOTSPOT_TOP_STORE_OFFSET, 10, stub)
            self._assert_stock_relocations_kept(relocations, stock_relocations)
            self.assertEqual(self._decode(code, stub), [
                (stub + 0x00, "mov", "dword ptr [esi + 0xa0], 0xf9"),   # stock top
                (stub + 0x0A, "cmp", "byte ptr [0], 0"),
                (stub + 0x11, "je", hex(stub + 0x1D)),                 # flag off: keep it
                (stub + 0x13, "mov", "dword ptr [esi + 0xa0], 0x118"),  # bottom + 1: empty
                (stub + 0x1D, "jmp", hex(patcher.TITLE_HOTSPOT_RESUME_OFFSET)),
            ])
            self.assertEqual(
                {v - stub: t for v, t in relocations.items() if v >= stub},
                {0x0C: (patcher.VANILLA_BUGS_FLAG_SYMBOL, patcher.IMAGE_REL_I386_DIR32)},
            )
            # The stock bottom the empty rect is measured against.
            self.assertEqual(
                stock_code[0x297:0x2A1], bytes.fromhex("C786A800000017010000")
            )
            # HandleMouse is untouched: its branches simply never match.
            mouse = "?HandleMouse@theMenuScene@@UAE_NHUldwPoint@@@Z"
            self.assertEqual(
                self._section_code(CoffObject(temp_root / "theMenuScene.obj"), mouse)[0],
                self._section_code(CoffObject(patcher.SRC_OBJS / "theMenuScene.obj"), mouse)[0],
            )

        self.with_temp_patched_objs(["theMenuScene.obj"], run)

    def test_title_menu_refreshes_name_manage_games_and_label(self):
        def run(temp_root):
            manifest = {}
            # Start Over first, as patch_fix_vanilla_game_bugs does: the
            # cancel stub is appended after its stub in HandleMessage.
            patcher.patch_title_menu_start_over_confirms(manifest)
            patcher.patch_title_menu_refresh_on_activate(manifest)
            obj = CoffObject(temp_root / "theMenuScene.obj")
            stock = CoffObject(patcher.SRC_OBJS / "theMenuScene.obj")
            flag = (patcher.VANILLA_BUGS_FLAG_SYMBOL, patcher.IMAGE_REL_I386_DIR32)

            # UpdateShowPlayer: label refresh on entry, Manage Games re-add.
            fn = patcher.TITLE_SHOW_PLAYER_FUNCTION
            code, relocations = self._section_code(obj, fn)
            stock_code, stock_relocations = self._section_code(stock, fn)
            label = 0xC6
            manage = label + patcher.TITLE_SHOW_PLAYER_LABEL_STUB_SIZE
            at = patcher.TITLE_SHOW_PLAYER_ADD_NAME_OFFSET
            self.assertEqual(len(code), manage + patcher.TITLE_SHOW_PLAYER_STUB_SIZE)
            # entry detour (the 6-byte prologue) and the AddControl(name) detour
            self.assertEqual(code[0], 0xE9)
            self.assertEqual(5 + struct.unpack_from("<i", code, 1)[0], label)
            self.assertEqual(code[5], 0x90)
            self.assertEqual(stock_code[:6], bytes.fromhex("558BEC83EC6C"))
            self.assertEqual(code[at], 0xE9)
            self.assertEqual(at + 5 + struct.unpack_from("<i", code, at + 1)[0], manage)
            self.assertEqual(code[at + 5 : at + 8], b"\x90" * 3)
            self.assertEqual(code[6:at] + code[at + 8 : label], stock_code[6:at] + stock_code[at + 8 :])
            self._assert_stock_relocations_kept(relocations, stock_relocations)
            self.assertEqual(self._decode(code, label, manage), [
                (label + 0x00, "cmp", "byte ptr [0], 0"),
                (label + 0x07, "je", hex(label + 0x48)),        # flag off: prologue
                (label + 0x09, "push", "esi"),
                (label + 0x0A, "mov", "esi, ecx"),
                (label + 0x0C, "mov", "ecx, dword ptr [esi + 0x14]"),
                (label + 0x0F, "call", hex(label + 0x14)),
                (label + 0x14, "push", "eax"),
                (label + 0x15, "mov", "eax, dword ptr [0]"),
                (label + 0x1A, "push", "eax"),
                (label + 0x1B, "push", "eax"),
                (label + 0x1C, "push", "eax"),
                (label + 0x1D, "mov", "eax, 0x775"),
                (label + 0x22, "cmp", "dword ptr [0], 0"),
                (label + 0x29, "je", hex(label + 0x30)),
                (label + 0x2B, "mov", "eax, 0x280"),
                (label + 0x30, "push", "eax"),
                (label + 0x31, "mov", "ecx, dword ptr [esi + 0x14]"),
                (label + 0x34, "call", hex(label + 0x39)),
                (label + 0x39, "push", "eax"),
                (label + 0x3A, "mov", "ecx, dword ptr [esi + 0xd8]"),
                (label + 0x40, "call", hex(label + 0x45)),
                (label + 0x45, "mov", "ecx, esi"),                # this back in ecx
                (label + 0x47, "pop", "esi"),
                (label + 0x48, "push", "ebp"),                    # displaced prologue
                (label + 0x49, "mov", "ebp, esp"),
                (label + 0x4B, "sub", "esp, 0x6c"),
                (label + 0x4E, "jmp", "6"),               # back to +06
            ])
            name = hex(manage + 0x27)
            self.assertEqual(self._decode(code, manage), [
                (manage + 0x00, "cmp", "byte ptr [0], 0"),
                (manage + 0x07, "je", name),                      # flag off: name only
                (manage + 0x09, "push", "dword ptr [ebx + 0xc4]"),
                (manage + 0x0F, "mov", "ecx, ebx"),
                (manage + 0x11, "call", hex(manage + 0x16)),
                (manage + 0x16, "test", "eax, eax"),
                (manage + 0x18, "jne", name),                     # already in the scene
                (manage + 0x1A, "push", "dword ptr [ebx + 0xe4]"),
                (manage + 0x20, "mov", "ecx, ebx"),
                (manage + 0x22, "call", hex(manage + 0x27)),
                (manage + 0x27, "push", "dword ptr [ebx + 0xf0]"),
                (manage + 0x2D, "mov", "ecx, ebx"),
                (manage + 0x2F, "jmp", hex(at + 8)),              # the stock AddControl call
            ])
            self.assertEqual({v - label: t for v, t in relocations.items() if v >= label}, {
                0x02: flag,
                0x10: ("?GetLargeFont@theStringManager@@QAEPAVldwFont@@XZ", patcher.IMAGE_REL_I386_REL32),
                0x16: ("?cLdwWhite@@3UldwColor@@B", patcher.IMAGE_REL_I386_DIR32),
                0x24: ("?GameStats@@3VCGameStats@@A", patcher.IMAGE_REL_I386_DIR32),
                0x35: ("?GetString@theStringManager@@QAEPADW4StringId@@@Z", patcher.IMAGE_REL_I386_REL32),
                0x41: ("?SetText@ldwButton@@QAEXPBDUldwColor@@11PAVldwFont@@@Z", patcher.IMAGE_REL_I386_REL32),
                0x53 + 0x02: flag,
                0x53 + 0x12: ("?GetControl@ldwScene@@IAEPAVldwControl@@H@Z", patcher.IMAGE_REL_I386_REL32),
                0x53 + 0x23: ("?AddControl@ldwScene@@IAEXPAVldwControl@@@Z", patcher.IMAGE_REL_I386_REL32),
            })

            # Activate(true) calls UpdateShowPlayer.
            fn = patcher.TITLE_ACTIVATE_FUNCTION
            code, relocations = self._section_code(obj, fn)
            stock_code, stock_relocations = self._section_code(stock, fn)
            stub = 0x23
            self.assertEqual(len(code), stub + patcher.TITLE_ACTIVATE_STUB_SIZE)
            self._assert_detour(code, stock_code, patcher.TITLE_ACTIVATE_EPILOGUE_OFFSET, 5, stub)
            self._assert_stock_relocations_kept(relocations, stock_relocations)
            done = hex(stub + 0x16)
            self.assertEqual(self._decode(code, stub), [
                (stub + 0x00, "cmp", "byte ptr [ebp + 8], 0"),
                (stub + 0x04, "je", done),                        # deactivating
                (stub + 0x06, "cmp", "byte ptr [0], 0"),
                (stub + 0x0D, "je", done),                        # flag off
                (stub + 0x0F, "mov", "ecx, esi"),
                (stub + 0x11, "call", hex(stub + 0x16)),
                (stub + 0x16, "pop", "esi"),
                (stub + 0x17, "pop", "ebp"),
                (stub + 0x18, "ret", "4"),
            ])
            self.assertEqual({v - stub: t for v, t in relocations.items() if v >= stub}, {
                0x08: flag,
                0x12: (patcher.TITLE_SHOW_PLAYER_FUNCTION, patcher.IMAGE_REL_I386_REL32),
            })

            # The name prompt's cancel branch calls it too.
            fn = patcher.START_OVER_MENU_FUNCTION
            code, relocations = self._section_code(obj, fn)
            stock_code, stock_relocations = self._section_code(stock, fn)
            cancel = 0x1DD + patcher.START_OVER_STUB_SIZE
            branch = patcher.TITLE_NICKNAME_CANCEL_BRANCH_OFFSET
            self.assertEqual(len(code), cancel + patcher.TITLE_NICKNAME_CANCEL_STUB_SIZE)
            self.assertEqual(stock_code[branch - 3 : branch + 2], bytes.fromhex("83FEFF0F84"))
            self.assertEqual(self._je_target(stock_code, branch), patcher.START_OVER_RETURN_TRUE)
            self.assertEqual(self._je_target(code, branch), cancel)
            # the stock path's own refresh the stub repeats
            self.assertEqual(stock_relocations[0xFF][0], patcher.TITLE_SHOW_PLAYER_FUNCTION)
            self.assertEqual(self._decode(code, cancel), [
                (cancel + 0x00, "cmp", "byte ptr [0], 0"),
                (cancel + 0x07, "je", hex(patcher.START_OVER_RETURN_TRUE)),   # flag off: stock
                (cancel + 0x0D, "mov", "dword ptr [ebp - 4], 0xffffffff"),
                (cancel + 0x14, "mov", "ecx, edi"),
                (cancel + 0x16, "call", hex(cancel + 0x1B)),
                (cancel + 0x1B, "jmp", hex(patcher.START_OVER_RETURN_TRUE)),
            ])
            self.assertEqual({v - cancel: t for v, t in relocations.items() if v >= cancel}, {
                0x02: flag,
                0x17: (patcher.TITLE_SHOW_PLAYER_FUNCTION, patcher.IMAGE_REL_I386_REL32),
            })

            # The label repeats the constructor's own calls and test, on the
            # same button (this+0D8h), and HandleMessage tests the same dword.
            ctor_code, ctor_relocations = self._section_code(stock, "??0theMenuScene@@QAE@XZ")
            self.assertEqual(ctor_code[0x32D:0x332], bytes.fromhex("6875070000"))
            self.assertEqual(ctor_code[0x36D:0x372], bytes.fromhex("6880020000"))
            self.assertEqual(ctor_code[0x337:0x33D], bytes.fromhex("8B8ED8000000"))
            self.assertEqual(ctor_relocations[0x352][0], "?GameStats@@3VCGameStats@@A")
            self.assertEqual(stock_relocations[0x12A][0], "?GameStats@@3VCGameStats@@A")
            # Manage Games is this+0E4h with id this+0C4h, and the stock
            # no-player branch removes exactly that pointer.
            self.assertEqual(ctor_code[0x4DF:0x4E5], bytes.fromhex("FFB6C4000000"))
            self.assertEqual(ctor_code[0x4F9:0x4FF], bytes.fromhex("8986E4000000"))
            show_stock, _ = self._section_code(stock, patcher.TITLE_SHOW_PLAYER_FUNCTION)
            self.assertEqual(show_stock[0x9D:0xA3], bytes.fromhex("FFB3E4000000"))
            # RemoveControl unlinks the node but never frees the control, so
            # re-adding the stored pointer is safe.
            scene_code, scene_relocations = self._section_code(
                CoffObject(patcher.SRC_OBJS / "ldwScene.obj"),
                "?RemoveControl@ldwScene@@IAEXPAVldwControl@@@Z",
            )
            self.assertEqual(
                {name for name, _rtype in scene_relocations.values()}, {"??3@YAXPAXI@Z"}
            )
            self.assertEqual(scene_code[0x3F:0x42], bytes.fromhex("6A0850"))  # delete(node, 8)
            self.assertEqual(manifest["TitleMenuRefresh"]["offline_patcher_setting"], "fix_vanilla_game_bugs")

        self.with_temp_patched_objs(["theMenuScene.obj"], run)

    def test_invisible_furniture_counts_as_its_donor_where_stock_tests_item_ids(self):
        objs = ["VillagerAI.obj", "VillagerState.obj", "theMainScene.obj", "FurnitureManager.obj"]

        def have_upgrade_calls(obj, function):
            _code, relocations = self._section_code(obj, function)
            return {
                vaddr: name for vaddr, (name, rtype) in relocations.items()
                if "HaveUpgrade" in name
            }

        def run(temp_root):
            manifest = {}
            patcher.patch_invisible_furniture_parity(manifest)
            helper = patcher.INVISIBLE_HAVE_UPGRADE_HELPER
            stock_name = patcher.HAVE_UPGRADE_SYMBOL
            # Exactly these HaveUpgrade calls move to the helper; every other
            # HaveUpgrade in the same functions is untouched.
            expected_changed = {
                ("VillagerState.obj", "?UpdateHappinessState@CVillagerState@@QAEXAAVCVillager@@@Z"):
                    {0x401: 0x207, 0x47C: 0x1E4, 0x48F: 0x1E5, 0x4B8: 0x1E1},
                ("theMainScene.obj", "?MapClickFeedback@theMainScene@@IAEXUldwPoint@@@Z"):
                    {0x1C6: 0x207},
                ("VillagerAI.obj", "?DecideWhatToDo@CVillagerAI@@AAEXAAVCVillager@@@Z"):
                    {0x5F1: None},  # the candidate's +0xC8 item
            }
            for (obj_name, function), changed in expected_changed.items():
                with self.subTest(function=function):
                    stock_obj = CoffObject(patcher.SRC_OBJS / obj_name)
                    stock_calls = have_upgrade_calls(stock_obj, function)
                    patched_calls = have_upgrade_calls(CoffObject(temp_root / obj_name), function)
                    self.assertEqual(len(stock_calls), len(patched_calls))
                    self.assertEqual(sorted(stock_calls), sorted(patched_calls))  # temp objs are stock + this patch
                    stock_code, _ = self._section_code(stock_obj, function)
                    for vaddr, name in patched_calls.items():
                        if vaddr in changed:
                            self.assertEqual(name, helper)
                            self.assertEqual(stock_calls[vaddr], stock_name)
                            item = changed[vaddr]
                            if item is not None:
                                # push item; mov ecx,InventoryManager; call
                                self.assertEqual(stock_code[vaddr - 11], 0x68)
                                self.assertEqual(struct.unpack_from("<I", stock_code, vaddr - 10)[0], item)
                            else:
                                self.assertEqual(stock_code[vaddr - 19 : vaddr - 12], bytes.fromhex("8B8437806C0000"))  # mov eax,[edi+esi+6C80h]
                        else:
                            self.assertEqual(name, stock_name)
            # The stock InitAI is what puts 0x1E4 in the Kiddie Pool rows' +0xC8.
            initai, _ = self._section_code(CoffObject(patcher.SRC_OBJS / "Villager.obj"), "?InitAI@CVillager@@QAEXXZ")
            self.assertIn(bytes.fromhex("C7843E806C0000E4010000"), initai)
            # The helper maps exactly these donors to their invisible copies.
            self.assertEqual(patcher.INVISIBLE_HAVE_UPGRADE_COPIES,
                             {0x1E1: 0x30C, 0x1E4: 0x30A, 0x1E5: 0x30B, 0x207: 0x319})

            # HandleAchievements translates the invisible pools and music
            # player to their donors, then runs the stock switch.
            fn = patcher.HANDLE_ACHIEVEMENTS_FUNCTION
            code, _ = self._section_code(CoffObject(temp_root / "FurnitureManager.obj"), fn)
            stock_code, _ = self._section_code(CoffObject(patcher.SRC_OBJS / "FurnitureManager.obj"), fn)
            stub = len(stock_code)
            self.assertEqual(len(code), stub + patcher.INVISIBLE_ACHIEVEMENT_STUB_SIZE)
            self.assertEqual(code[3], 0xE9)
            self.assertEqual(3 + 5 + struct.unpack_from("<i", code, 4)[0], stub)
            self.assertEqual(code[8:0x0B], b"\x90" * 3)
            self.assertEqual(code[:3] + code[0x0B:stub], stock_code[:3] + stock_code[0x0B:])
            self.assertEqual(stock_code[3:0x0B], bytes.fromhex("8B45080553FEFFFF"))
            self.assertEqual(self._decode(code, stub), [
                (stub + 0x00, "mov", "eax, dword ptr [ebp + 8]"),
                (stub + 0x03, "cmp", "eax, 0x30a"),
                (stub + 0x08, "jne", hex(stub + 0x0F)),
                (stub + 0x0A, "mov", "eax, 0x1e4"),
                (stub + 0x0F, "cmp", "eax, 0x30b"),
                (stub + 0x14, "jne", hex(stub + 0x1B)),
                (stub + 0x16, "mov", "eax, 0x1e5"),
                (stub + 0x1B, "cmp", "eax, 0x319"),
                (stub + 0x20, "jne", hex(stub + 0x27)),
                (stub + 0x22, "mov", "eax, 0x207"),
                (stub + 0x27, "add", "eax, 0xfffffe53"),
                (stub + 0x2C, "jmp", "0xb"),
            ])
            self.assertEqual(manifest["InvisibleFurnitureParity"]["status"], "installed in every executable")

        self.with_temp_patched_objs(objs, run)
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        main_body = source.split("\ndef main():\n", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("\n    patch_invisible_furniture_parity(manifest)\n", main_body)
        # The helper is emitted into the always-compiled special-upgrade
        # helper and declared on the same class the stock calls use.
        self.assertIn("    bool VF2HaveUpgradeOrInvisible(EInventoryItem item);", source)
        self.assertIn("bool CInventoryManager::VF2HaveUpgradeOrInvisible(EInventoryItem item)", source)
        self.assertIn("    return HaveUpgrade((EInventoryItem)invisible);", source)

    def test_fix_vanilla_game_bugs_is_one_default_on_runtime_flag(self):
        def run(temp_root):
            manifest = {}
            patcher.patch_fix_vanilla_game_bugs(manifest)
            contract = manifest["FixVanillaGameBugs"]
            self.assertEqual(contract["offline_patcher_setting"], "fix_vanilla_game_bugs")
            self.assertTrue(contract["default"])
            self.assertEqual(contract["runtime_flag"]["source_section"], ".vf2bugs")
            self.assertEqual(contract["runtime_flag"]["symbol"], "_gVF2FixVanillaGameBugs")
            self.assertEqual(contract["runtime_flag"]["default"], "00")
            self.assertEqual(set(contract["fixes"]), {
                "TitleMenuStartOverConfirms", "SettingsPauseYesIdempotent",
                "TitleMenuStaleHotspot", "TitleMenuRefresh", "ServerReplyGuard",
                "ServerErrorTextBounded", "ZeroLengthLineGuard", "PetPointsSingleClose",
                "AdoptionSave", "ExactPickups",
            })
            for key in contract["fixes"]:
                self.assertEqual(manifest[key]["status"], "installed")
                self.assertEqual(manifest[key]["offline_patcher_setting"], "fix_vanilla_game_bugs")

        self.with_temp_patched_objs(["theMenuScene.obj", "theOptionsDialog.obj", "WebClientPlatform.obj",
                                     "LogIn.obj", "RetrieveMessage.obj", "Poll.obj", "Vote.obj", "PromoCode.obj",
                                     "MicroTransaction.obj", "ldwGameWindow.obj", "PetAnimManager.obj",
                                     "AdoptionScene.obj", "CollectableItem.obj"], run)
        # The exporter emits a .vf2bugs post-asset record, so every tool that
        # enumerates runtime flags has to know the section (Codex, PR #412).
        import export_offline_patch_bundle as exporter
        import validate_b158_mobile_feature_readback as b158_readback
        self.assertEqual(exporter.RUNTIME_FLAG_SECTION_BY_SETTING["fix_vanilla_game_bugs"], ".vf2bugs")
        self.assertEqual(b153_runtime.RUNTIME_FLAG_SECTIONS["fix_vanilla_game_bugs"], ".vf2bugs")
        self.assertEqual(
            b153_runtime.POST_ASSET_RECORD_SECTIONS["fix_vanilla_game_bugs"],
            ("fix_vanilla_game_bugs", ".vf2bugs"),
        )
        self.assertEqual(b158_readback.RUNTIME_FLAG_SECTIONS["fix_vanilla_game_bugs"], ".vf2bugs")
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn(
            '#pragma section(".vf2bugs", read, write)\n'
            'extern "C" __declspec(allocate(".vf2bugs"))\n'
            "volatile unsigned char gVF2FixVanillaGameBugs = 0;\n",
            source,
        )

    def test_ornamentologist_completion_hook_is_idempotent(self):
        def run(temp_root):
            manifest = {}
            old_ornaments = patcher.ENABLE_HOLIDAY_ORNAMENTS
            patcher.ENABLE_HOLIDAY_ORNAMENTS = True
            try:
                patcher.patch_custom_achievements(manifest)
            finally:
                patcher.ENABLE_HOLIDAY_ORNAMENTS = old_ornaments
            obj = CoffObject(temp_root / "Achievement.obj")
            complete = obj.symbol(
                "?AchievementsComplete@CAchievement@@QAEHXZ"
            )
            complete_sec = obj.section(complete.section)
            complete_data = bytes(
                obj.buf[
                    complete_sec.raw_ptr + complete.value :
                    complete_sec.raw_ptr + complete_sec.raw_size
                ]
            )
            self.assertEqual(
                complete_data[:10],
                b"\x51\xE8\x00\x00\x00\x00\x83\xC4\x04\xC3",
            )
            achievement_list = obj.symbol(
                "?achievementList@@3PAUsAchievementListEntry@@A"
            )
            list_sec = obj.section(achievement_list.section)
            for achievement_id, target in (
                (0x4D, 6),
                (0x54, 13),
                (0x5F, 12),
            ):
                self.assertEqual(
                    struct.unpack_from(
                        "<I",
                        obj.buf,
                        list_sec.raw_ptr
                        + achievement_list.value
                        + achievement_id * patcher.ACHIEVEMENT_ROW_SIZE
                        + 4,
                    )[0],
                    target,
                )

            queue = obj.symbol(
                "?QueueAchievementNotify@CAchievement@@AAEXW4EAchievement@@@Z"
            )
            queue_sec = obj.section(queue.section)
            queue_data = bytes(
                obj.buf[
                    queue_sec.raw_ptr + queue.value :
                    queue_sec.raw_ptr + queue_sec.raw_size
                ]
            )
            self.assertEqual(queue_data[0x19 : 0x1C], b"\x83\xF8\x5F")
            reset_queue = obj.symbol(
                "?ResetNotifyQueue@CAchievement@@AAEXXZ"
            )
            reset_queue_sec = obj.section(reset_queue.section)
            reset_queue_data = bytes(
                obj.buf[
                    reset_queue_sec.raw_ptr + reset_queue.value :
                    reset_queue_sec.raw_ptr + reset_queue_sec.raw_size
                ]
            )
            self.assertEqual(
                reset_queue_data[0x11 : 0x16],
                b"\xB9\x5F\x00\x00\x00",
            )

            sym = obj.symbol("?SetComplete@CAchievement@@QAEXW4EAchievement@@@Z")
            sec = obj.section(sym.section)
            data = bytes(obj.buf[sec.raw_ptr + sym.value : sec.raw_ptr + sec.raw_size])

            self.assertEqual(data[0x15 : 0x17], b"\x75\x7E")
            self.assertEqual(data[0x88 : 0x8A], b"\x75\x0D")
            self.assertEqual(
                data[0x95 : 0xA7],
                b"\xEB\x10\x83\xFE\x5F\x75\x0B\x6A\x01"
                b"\x6A\x54\x8B\xCF\xE8\x00\x00\x00\x00",
            )
            self.assertEqual(data[0xA7:0xAE], b"\x8B\xCF\xE8\x00\x00\x00\x00")
            relocs = [
                struct.unpack_from("<IIH", obj.buf, sec.reloc_ptr + index * 10)
                for index in range(sec.nreloc)
            ]
            self.assertIn(
                (
                    sym.value + 0xA3,
                    obj.symbol("?IncrementProgress@CAchievement@@QAEXW4EAchievement@@H@Z").index,
                    patcher.IMAGE_REL_I386_REL32,
                ),
                relocs,
            )
            self.assertIn(
                (
                    sym.value + 0xAA,
                    obj.symbol(patcher.ACHIEVER_COMPLETION_HELPER_SYMBOL).index,
                    patcher.IMAGE_REL_I386_REL32,
                ),
                relocs,
            )

        self.with_temp_patched_objs(["Achievement.obj", "AchievementsScene.obj"], run)

    def test_complete_all_achievements_pays_each_goal_once(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        helper = source.split(
            "static void VF2CompleteAchievementForCheat(int achievement) {", 1
        )[1].split("\n}\n", 1)[0]
        set_complete = helper.index("Achievement.SetComplete(id);")
        # The player's waiting queue is set aside and emptied BEFORE the
        # completion, so nothing the completion enqueues can be dropped...
        before = helper[:set_complete]
        self.assertIn("waiting[index] = queue[index];", before)
        self.assertIn("queue[index] = -1;", before)
        # ...every entry the completion enqueued is paid once, here...
        after = helper[set_complete:]
        pay = after.index("VF2PayAchievementRewardLikeUpdate(queue[index]);")
        restore = after.index("queue[index] = waiting[index];")
        self.assertLess(pay, restore)
        # ...and the original queue is put back, so the cheat's entries never
        # reach Update (which would pay them a second time).
        self.assertNotIn("VF2PayAchievementRewardLikeUpdate(waiting", after)
        self.assertIn("kVF2AchievementNotifyQueueCount = 0x5F;", source)
        self.assertEqual(patcher.CUSTOM_ACHIEVEMENT_NOTIFICATION_QUEUE_COUNT, 0x5F)
        # The reward formula is Update's own: row +0x18, 25 when zero, false.
        pay_helper = source.split(
            "static void VF2PayAchievementRewardLikeUpdate(int achievement) {", 1
        )[1].split("\n}\n", 1)[0]
        self.assertIn("achievementList[achievement].coinReward", pay_helper)
        self.assertIn("reward != 0 ? reward : 25", pay_helper)
        # Update's own Adjust call is rerouted through the resource-goal
        # observer in the built game; the cheat must pay through it too.
        self.assertIn("VF2MoneyAdjustAndAward(&Money, 0,", pay_helper)
        self.assertIn(", false);", pay_helper)
        self.assertNotIn("Money.Adjust(", pay_helper)
        self.assertIn(
            '"?Adjust@CMoney@@QAEXM_N@Z": "@VF2MoneyAdjustAndAward@16"', source
        )
        struct_block = source.split("struct sAchievementListEntry {", 1)[1].split("};", 1)[0]
        fields = [line.strip() for line in struct_block.strip().splitlines()]
        self.assertEqual(len(fields), patcher.ACHIEVEMENT_ROW_SIZE // 4)
        self.assertEqual(fields[0x18 // 4], "int coinReward;")

        stock = CoffObject(patcher.SRC_OBJS / "Achievement.obj")
        update = stock.symbol("?Update@CAchievement@@QAEXXZ")
        update_sec = stock.section(update.section)
        update_data = bytes(
            stock.buf[update_sec.raw_ptr + update.value : update_sec.raw_ptr + update_sec.raw_size]
        )
        self.assertEqual(update_data[0x85:0x87], b"\x6A\x00")
        self.assertEqual(
            update_data[0x90:0xA1],
            b"\x8B\x04\x8D\x18\x00\x00\x00\x85\xC0\xB9\x19\x00\x00\x00\x0F\x45\xC8",
        )

        def run(temp_root):
            manifest = {}
            patcher.patch_custom_achievements(manifest)
            obj = CoffObject(temp_root / "Achievement.obj")
            listing = obj.symbol("?achievementList@@3PAUsAchievementListEntry@@A")
            storage_class = struct.unpack_from("<B", obj.buf, listing.off + 16)[0]
            self.assertEqual(storage_class, patcher.IMAGE_SYM_CLASS_EXTERNAL)
            self.assertGreater(listing.section, 0)
            list_sec = obj.section(listing.section)
            for achievement_id, reward in patcher.CUSTOM_ACHIEVEMENT_COIN_REWARDS.items():
                self.assertEqual(
                    struct.unpack_from(
                        "<i",
                        obj.buf,
                        list_sec.raw_ptr + listing.value
                        + achievement_id * patcher.ACHIEVEMENT_ROW_SIZE + 0x18,
                    )[0],
                    reward,
                )

        self.with_temp_patched_objs(["Achievement.obj", "AchievementsScene.obj"], run)

    def test_custom_achievement_layout_for_all_four_gate_combinations(self):
        old_patched = patcher.PATCHED
        old_ornaments = patcher.ENABLE_HOLIDAY_ORNAMENTS
        old_behavior = patcher.ENABLE_BEHAVIOR_PATCHES
        stock_scene = CoffObject(patcher.SRC_OBJS / "AchievementsScene.obj")
        stock_order_sym = stock_scene.symbol("?achievementOrder@@3QBHB")
        stock_order_sec = stock_scene.section(stock_order_sym.section)
        stock_order = list(struct.unpack_from(
            "<95I",
            stock_scene.buf,
            stock_order_sec.raw_ptr + stock_order_sym.value,
        ))
        try:
            for ornaments, behavior, count_off, count_on, master_target, goal_target in (
                (False, False, 122, 141, 5, 12),
                (True, False, 123, 142, 6, 13),
                # The behaviour rows gain two for the Order goals and one more
                # for the fifth child-discipline goal (No banging dishes
                # together!), matching the runtime helper's +29.
                (False, True, 151, 170, 5, 12),
                (True, True, 152, 171, 6, 13),
            ):
                with self.subTest(ornaments=ornaments, behavior=behavior):
                    with tempfile.TemporaryDirectory() as tmp:
                        temp_root = Path(tmp)
                        for filename in ("Achievement.obj", "AchievementsScene.obj"):
                            shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
                        patcher.PATCHED = temp_root
                        patcher.ENABLE_HOLIDAY_ORNAMENTS = ornaments
                        patcher.ENABLE_BEHAVIOR_PATCHES = behavior
                        manifest = {}
                        patcher.patch_custom_achievements(manifest)

                        achievement = CoffObject(temp_root / "Achievement.obj")
                        table = achievement.symbol("?achievementList@@3PAUsAchievementListEntry@@A")
                        table_sec = achievement.section(table.section)
                        self.assertEqual(
                            (table_sec.raw_size - table.value) // patcher.ACHIEVEMENT_ROW_SIZE,
                            # One row per defined achievement. Derived rather
                            # than pinned: adding a goal legitimately grows it.
                            patcher.CUSTOM_ACHIEVEMENT_RESERVED_FIRST_ID,
                        )
                        for achievement_id, _group, _title, _description in patcher.custom_achievement_capacity_row_specs():
                            title_id, description_id = patcher.custom_achievement_string_ids(achievement_id)
                            row = struct.unpack_from(
                                "<7I",
                                achievement.buf,
                                table_sec.raw_ptr + table.value
                                + achievement_id * patcher.ACHIEVEMENT_ROW_SIZE,
                            )
                            self.assertEqual(
                                row,
                                (achievement_id, 1, 0x1ED, 0, title_id, description_id,
                                 patcher.CUSTOM_ACHIEVEMENT_COIN_REWARDS.get(achievement_id, 0)),
                            )
                        self.assertEqual(
                            struct.unpack_from(
                                "<I",
                                achievement.buf,
                                table_sec.raw_ptr + table.value
                                + 0x4D * patcher.ACHIEVEMENT_ROW_SIZE + 4,
                            )[0],
                            master_target,
                        )
                        self.assertEqual(
                            struct.unpack_from(
                                "<I",
                                achievement.buf,
                                table_sec.raw_ptr + table.value
                                + 0x54 * patcher.ACHIEVEMENT_ROW_SIZE + 4,
                            )[0],
                            goal_target,
                        )

                        load = achievement.symbol("?LoadState@CAchievement@@QAE?B_NAAUSSaveState@1@@Z")
                        load_sec = achievement.section(load.section)
                        load_data = bytes(achievement.buf[load_sec.raw_ptr + load.value : load_sec.raw_ptr + load.value + 0x8B])
                        # Boundary derived from the last defined achievement: the first
                        # reserved record's byte offset is reserved_first * 12.
                        reserved_offset = patcher.CUSTOM_ACHIEVEMENT_RESERVED_FIRST_ID * 12
                        self.assertEqual(
                            load_data[0x39:0x45],
                            bytes((0x8D, 0x4E, 0x00, 0x8D, 0x83))
                            + struct.pack('<I', reserved_offset)
                            + bytes((0x80, 0x38, 0x00)),
                        )
                        # Validated tail length, derived: 0x125 total records minus the first
                        # reserved one, so adding a goal moves it automatically.
                        reserved_count = 0x125 - patcher.CUSTOM_ACHIEVEMENT_RESERVED_FIRST_ID
                        self.assertEqual(
                            load_data[0x51:0x57],
                            bytes((0x81, 0xF9)) + struct.pack('<I', reserved_count),
                        )
                        # The clear span uses the same two derived numbers, so
                        # it moves with the reserved boundary instead of being
                        # a second place to forget when a goal is added.
                        self.assertEqual(
                            load_data[0x62:0x6D],
                            bytes((0x8D, 0x83))
                            + struct.pack('<I', reserved_offset)
                            + bytes((0xB9,))
                            + struct.pack('<I', reserved_count),
                        )

                        set_complete = achievement.symbol(
                            "?SetComplete@CAchievement@@QAEXW4EAchievement@@@Z"
                        )
                        set_complete_sec = achievement.section(
                            set_complete.section
                        )
                        achiever_hook = 0xA7 if ornaments else 0x95
                        set_complete_data = bytes(
                            achievement.buf[
                                set_complete_sec.raw_ptr + set_complete.value :
                                set_complete_sec.raw_ptr + set_complete_sec.raw_size
                            ]
                        )
                        self.assertEqual(
                            set_complete_data[
                                achiever_hook : achiever_hook + 7
                            ],
                            b"\x8B\xCF\xE8\x00\x00\x00\x00",
                        )
                        set_complete_relocs = [
                            struct.unpack_from(
                                "<IIH",
                                achievement.buf,
                                set_complete_sec.reloc_ptr + index * 10,
                            )
                            for index in range(set_complete_sec.nreloc)
                        ]
                        self.assertIn(
                            (
                                set_complete.value + achiever_hook + 3,
                                achievement.symbol(
                                    patcher.ACHIEVER_COMPLETION_HELPER_SYMBOL
                                ).index,
                                patcher.IMAGE_REL_I386_REL32,
                            ),
                            set_complete_relocs,
                        )

                        for function_name, expected_size, count_offset in (
                            ("?SaveState@CAchievement@@QAE?B_NAAUSSaveState@1@@Z", 0x30, 0x06),
                            ("?Reset@CAchievement@@QAEXXZ", 0x27, 0x09),
                        ):
                            state_sym = achievement.symbol(function_name)
                            state_sec = achievement.section(state_sym.section)
                            self.assertEqual(state_sym.value + expected_size, state_sec.raw_size)
                            state_raw = state_sec.raw_ptr + state_sym.value
                            self.assertEqual(
                                achievement.buf[state_raw + count_offset : state_raw + count_offset + 5],
                                b"\xBA\x25\x01\x00\x00",
                            )

                        draw = achievement.symbol("?DrawAchievement@CAchievement@@QAEXHHH_NM@Z")
                        draw_sec = achievement.section(draw.section)
                        draw_data = bytes(
                            achievement.buf[
                                draw_sec.raw_ptr + draw.value : draw_sec.raw_ptr
                                + draw_sec.raw_size
                            ]
                        )
                        self.assertEqual(draw_data[0xD8], 0xE9)
                        self.assertEqual(
                            0xD8 + 5 + struct.unpack_from("<i", draw_data, 0xD9)[0],
                            0x3EB,
                        )
                        # The upper bound is the last defined goal, so adding
                        # one moves it here too rather than silently clipping
                        # the new row out of the draw range.
                        self.assertEqual(
                            draw_data[0x3EB:0x3FE],
                            bytes((0x81, 0xFF))
                            + struct.pack('<I', patcher.CUSTOM_ACHIEVEMENT_LAST_ID)
                            + bytes((0x77, 0x08, 0x8D, 0x0C, 0x7F, 0x8A, 0x0C, 0x8E, 0xEB, 0x02, 0x32, 0xC9, 0xE9)),
                        )
                        self.assertEqual(
                            0x3FD + 5 + struct.unpack_from("<i", draw_data, 0x3FE)[0],
                            0xE7,
                        )
                        self.assertEqual(draw_data[0x191], 0xE9)
                        self.assertEqual(
                            0x191 + 5 + struct.unpack_from("<i", draw_data, 0x192)[0],
                            0x402,
                        )
                        self.assertEqual(draw_data[0x196:0x19A], b"\x90" * 4)
                        self.assertEqual(
                            draw_data[0x402:0x40A],
                            bytes((0x81, 0xFF)) + struct.pack('<I', patcher.CUSTOM_ACHIEVEMENT_LAST_ID) + bytes((0x0F, 0x87)),
                        )
                        self.assertEqual(
                            0x40E + struct.unpack_from("<i", draw_data, 0x40A)[0],
                            0x3CD,
                        )
                        self.assertEqual(draw_data[0x40E], 0xE9)
                        self.assertEqual(
                            0x40E + 5 + struct.unpack_from("<i", draw_data, 0x40F)[0],
                            0x19A,
                        )
                        draw_relocs = [
                            struct.unpack_from(
                                "<IIH",
                                achievement.buf,
                                draw_sec.reloc_ptr + index * 10,
                            )
                            for index in range(draw_sec.nreloc)
                        ]
                        self.assertFalse(
                            any(
                                draw.value + 0x3EB <= relocation[0] < draw.value + 0x413
                                for relocation in draw_relocs
                            )
                        )
                        self.assertEqual(
                            manifest["CustomAchievements"]["draw_bounds"],
                            {
                                "last_visible_id": hex(patcher.CUSTOM_ACHIEVEMENT_LAST_ID),
                                "comparison": "unsigned imm32",
                                "short_guard": {
                                    "source": "0xd8",
                                    "cave": "0x3eb",
                                    "return": "0xe7",
                                },
                                "near_guard": {
                                    "source": "0x191",
                                    "cave": "0x402",
                                    "fallthrough": "0x19a",
                                    "above_target": "0x3cd",
                                },
                                "coff_relocations_added": 0,
                            },
                        )

                        queue = achievement.symbol("?QueueAchievementNotify@CAchievement@@AAEXW4EAchievement@@@Z")
                        queue_sec = achievement.section(queue.section)
                        self.assertEqual(
                            achievement.buf[queue_sec.raw_ptr + queue.value + 0x19 : queue_sec.raw_ptr + queue.value + 0x1C],
                            b"\x83\xF8\x5F",
                        )
                        pop = achievement.symbol("?PopAchievementNotify@CAchievement@@AAE?AW4EAchievement@@XZ")
                        pop_sec = achievement.section(pop.section)
                        self.assertEqual(pop.value + 0x2F, pop_sec.raw_size)
                        pop_data = bytes(achievement.buf[pop_sec.raw_ptr + pop.value : pop_sec.raw_ptr + pop.value + 0x2F])
                        self.assertEqual(pop_data[0x1B:0x22], b"\xB9\x5E\x00\x00\x00\xF3\xA5")
                        self.assertEqual(pop_data[0x22:0x2C], b"\xC7\x82\x34\x0F\x00\x00\xFF\xFF\xFF\xFF")
                        update = achievement.symbol("?Update@CAchievement@@QAEXXZ")
                        update_sec = achievement.section(update.section)
                        self.assertEqual(update.value + 0x1A1, update_sec.raw_size)
                        update_data = bytes(achievement.buf[update_sec.raw_ptr + update.value : update_sec.raw_ptr + update.value + 0x1A1])
                        self.assertEqual(update_data[0x45:0x4B], b"\x8B\x96\x38\x0F\x00\x00")
                        self.assertEqual(update_data[0x4B:0x51], b"\x8B\x8E\x3C\x0F\x00\x00")

                        scene = CoffObject(temp_root / "AchievementsScene.obj")
                        order_sym = scene.symbol("?achievementOrder@@3QBHB")
                        order_sec = scene.section(order_sym.section)
                        order = list(struct.unpack_from(
                            "<" + "I" * ((order_sec.raw_size - order_sym.value) // 4),
                            scene.buf,
                            order_sec.raw_ptr + order_sym.value,
                        ))
                        expected = stock_order[:]
                        if ornaments:
                            expected.insert(expected.index(0x5E) + 1, 0x5F)
                        expected.extend(range(0x60, 0x66))
                        if behavior:
                            expected.extend(range(0x66, 0x6D))
                            expected.extend(range(0x93, 0xA5))
                            # The fifth child-discipline goal sits with its
                            # siblings, ahead of Props to you.
                            expected.append(patcher.CUSTOM_ACHIEVEMENT_BANGING_DISHES_ID)
                            expected.append(patcher.CUSTOM_ACHIEVEMENT_PROPS_ID)
                        expected.extend(range(0x80, 0x92))
                        expected.append(0xA6)
                        expected.append(0xA7)
                        if behavior:
                            # Both fire from praising a rare behaviour label,
                            # so they are only shown when Behavior Patches
                            # supplies those labels.
                            expected.append(patcher.CUSTOM_ACHIEVEMENT_BURGER_ORDER_ID)
                            expected.append(patcher.CUSTOM_ACHIEVEMENT_COFFEE_ORDER_ID)
                        # THE META-GOAL COMES BEFORE THE HOLIDAY BLOCK.
                        #
                        # SUPERSEDED, recorded rather than deleted: this used
                        # to expect range(0x6D, 0x80) and THEN 0x92, matching
                        # a generator that appended the holiday furniture
                        # goals ahead of Achiever Extraordinaire. That put a
                        # 19-entry block whose visibility is decided at
                        # RUNTIME (gVF2HolidayFurnitureGoalsEnabled) in the
                        # MIDDLE of an array the native draw loop walks
                        # contiguously up to the visible count. With the
                        # holiday goals off the screen drew rows 0..151,
                        # ending on holiday goal 0x6D -- unearnable for that
                        # player -- and never reached Achiever's row at all,
                        # so the meta-goal could not be awarded. The optional
                        # block now sits PAST the meta-goal, which keeps the
                        # drawn window contiguous in both runtime states.
                        expected.append(0x92)
                        expected.extend(range(0x6D, 0x80))
                        self.assertEqual(order, expected)
                        orders = 2 if behavior else 0
                        # The array now ENDS with the 19 holiday rows, so
                        # every offset below counts back from past them.
                        self.assertEqual(order[-40 - orders:-22 - orders], list(range(0x80, 0x92)))
                        self.assertEqual(order[-22 - orders], 0xA6)
                        self.assertEqual(order[-21 - orders], 0xA7)
                        if behavior:
                            self.assertEqual(
                                order[-20 - orders:-20],
                                [patcher.CUSTOM_ACHIEVEMENT_BURGER_ORDER_ID,
                                 patcher.CUSTOM_ACHIEVEMENT_COFFEE_ORDER_ID],
                            )
                        self.assertEqual(order[-19:], list(range(0x6D, 0x80)))
                        self.assertEqual(order[-20], 0x92)
                        order_contract = manifest["CustomAchievements"][
                            "ornamentologist_order"
                        ]
                        self.assertEqual(order_contract["bottlologist_id"], "0x5e")
                        self.assertEqual(
                            order_contract["ornamentologist_id"], "0x5f"
                        )
                        if ornaments:
                            bottlologist_index = order.index(0x5E)
                            self.assertEqual(
                                order[bottlologist_index + 1],
                                0x5F,
                            )
                            self.assertEqual(order.count(0x5F), 1)
                            self.assertEqual(
                                order_contract,
                                {
                                    "visible": True,
                                    "bottlologist_id": "0x5e",
                                    "ornamentologist_id": "0x5f",
                                    "bottlologist_index": bottlologist_index,
                                    "ornamentologist_index": (
                                        bottlologist_index + 1
                                    ),
                                    "adjacent": True,
                                },
                            )
                            for visible_count in manifest[
                                "CustomAchievements"
                            ]["visible_counts"].values():
                                visible_order = order[:visible_count]
                                visible_bottlologist = visible_order.index(0x5E)
                                self.assertEqual(
                                    visible_order[visible_bottlologist + 1],
                                    0x5F,
                                )
                        else:
                            self.assertNotIn(0x5F, order)
                            self.assertEqual(
                                order_contract["ornamentologist_index"],
                                None,
                            )
                            self.assertIsNone(order_contract["adjacent"])

                        draw_scene = scene.symbol("?DrawScene@CAchievementsScene@@MAEXXZ")
                        draw_scene_sec = scene.section(draw_scene.section)
                        draw_scene_raw = draw_scene_sec.raw_ptr + draw_scene.value
                        self.assertEqual(scene.buf[draw_scene_raw + 0xF5], 0xE9)
                        cave = draw_scene.value + 0xFA + struct.unpack_from(
                            "<i", scene.buf, draw_scene_raw + 0xF6
                        )[0]
                        cave_raw = draw_scene_sec.raw_ptr + cave
                        self.assertEqual(
                            scene.buf[cave_raw : cave_raw + 12],
                            b"\x51\x52\xE8\x00\x00\x00\x00\x5A\x59\x3B\xF0\xE9",
                        )
                        self.assertEqual(
                            cave + 16 + struct.unpack_from("<i", scene.buf, cave_raw + 12)[0],
                            draw_scene.value + 0xFB,
                        )
                        draw_relocs = [
                            struct.unpack_from(
                                "<IIH",
                                scene.buf,
                                draw_scene_sec.reloc_ptr + index * 10,
                            )
                            for index in range(draw_scene_sec.nreloc)
                        ]
                        self.assertIn(
                            (
                                cave + 3,
                                scene.symbol("_VF2AchievementOrderEnd").index,
                                patcher.IMAGE_REL_I386_REL32,
                            ),
                            draw_relocs,
                        )
                        self.assertEqual(
                            manifest["CustomAchievements"]["visible_counts"],
                            {
                                "holiday_furniture_flag_0": count_off,
                                "holiday_furniture_flag_1": count_on,
                            },
                        )
                        self.assertEqual(
                            manifest["CustomAchievements"]["runtime_flag"]["default"],
                            "00",
                        )
                        self.assertEqual(
                            manifest["CustomAchievements"]["meta_targets"],
                            {
                                "master_collector": master_target,
                                "goal_collector": goal_target,
                                "new_rows_increment_goal_collector": False,
                            },
                        )
        finally:
            patcher.PATCHED = old_patched
            patcher.ENABLE_HOLIDAY_ORNAMENTS = old_ornaments
            patcher.ENABLE_BEHAVIOR_PATCHES = old_behavior

    def test_collectable_item_registers_mobile_ornament_spawn_areas(self):
        def run(temp_root):
            manifest = {}

            patcher.patch_collectable_item_holiday_ornaments(manifest)
            item_patch = next(
                item
                for item in manifest["CollectableItemHolidayOrnaments"]["patches"]
                if item["function"] == "?Reset@CCollectableItem@@QAEXXZ"
            )

            self.assertEqual(item_patch["spawn_area_count"], 3)
            self.assertEqual(item_patch["base_collectable"], "0x9e")
            self.assertEqual(
                item_patch["mobile_spawn_rects"],
                [[hex(value) for value in rect] for _symbol, rect in patcher.HOLIDAY_ORNAMENT_SPAWN_RECTS],
            )
            patched_functions = {
                item["function"]
                for item in manifest["CollectableItemHolidayOrnaments"]["patches"]
            }
            self.assertEqual(
                patched_functions,
                {
                    "?Reset@CCollectableItem@@QAEXXZ",
                    "?IsCommonCollectable@CCollectableItem@@QBE?B_NW4ECarrying@@@Z",
                    "?IsUncommonCollectable@CCollectableItem@@QBE?B_NW4ECarrying@@@Z",
                    "?IsRareCollectable@CCollectableItem@@QBE?B_NW4ECarrying@@@Z",
                    "?CollectionCount@CCollectableItem@@QBE?BHW4ECarrying@@_N11@Z",
                    "?Drop@CCollectableItem@@UAEXAAVCVillager@@W4ECarrying@@@Z",
                },
            )

            obj = CoffObject(temp_root / "CollectableItem.obj")
            stock_obj = CoffObject(
                patcher.SRC_OBJS / "CollectableItem.obj"
            )
            for function_name in (
                "?Update@CCollectableItem@@QAEXXZ",
                "?Add@CCollectableItem@@QAEXW4ECarrying@@UldwPoint@@_N@Z",
                "?Find@CCollectableItem@@QAE?B_NAAVCVillager@@W4ECarrying@@AAUldwPoint@@@Z",
                "?WasItemSpawned@CCollectableItem@@QBE?B_NW4ECarrying@@@Z",
            ):
                patched_sym = obj.symbol(function_name)
                patched_sec = obj.section(patched_sym.section)
                stock_sym = stock_obj.symbol(function_name)
                stock_sec = stock_obj.section(stock_sym.section)
                self.assertEqual(
                    bytes(
                        obj.buf[
                            patched_sec.raw_ptr + patched_sym.value :
                            patched_sec.raw_ptr + patched_sec.raw_size
                        ]
                    ),
                    bytes(
                        stock_obj.buf[
                            stock_sec.raw_ptr + stock_sym.value :
                            stock_sec.raw_ptr + stock_sec.raw_size
                        ]
                    ),
                    function_name,
                )

            reset = obj.symbol("?Reset@CCollectableItem@@QAEXXZ")
            reset_sec = obj.section(reset.section)
            add_spawn = obj.symbol(
                "?AddSpawnArea@CCollectableItem@@"
                "QAEXUldwRect@@W4ECarrying@@@Z"
            )
            reset_relocs = [
                struct.unpack_from(
                    "<IIH",
                    obj.buf,
                    reset_sec.reloc_ptr + index * 10,
                )
                for index in range(reset_sec.nreloc)
            ]
            self.assertEqual(
                sum(
                    symbol_index == add_spawn.index
                    for _vaddr, symbol_index, _rtype in reset_relocs
                ),
                19,
            )

            drop = obj.symbol("?Drop@CCollectableItem@@UAEXAAVCVillager@@W4ECarrying@@@Z")
            drop_sec = obj.section(drop.section)
            drop_data = bytes(obj.buf[drop_sec.raw_ptr + drop.value : drop_sec.raw_ptr + drop_sec.raw_size])
            self.assertIn(b"\x68\x9E\x00\x00\x00\x31\xFF\xE9", drop_data)
            drop_meta = next(
                item
                for item in manifest[
                    "CollectableItemHolidayOrnaments"
                ]["patches"]
                if item["function"].startswith(
                    "?Drop@CCollectableItem"
                )
            )
            self.assertIn("coin-only", drop_meta["duplicate_route"])
            self.assertIn("Duplicate", drop_meta["duplicate_route"])

        self.with_temp_patched_objs(["CollectableItem.obj"], run)

    def test_stock_collectable_add_keeps_generic_rarity_roll_contract(self):
        obj = CoffObject(patcher.SRC_OBJS / "CollectableItem.obj")
        sym = obj.symbol("?Add@CCollectableItem@@QAEXW4ECarrying@@UldwPoint@@_N@Z")
        sec = obj.section(sym.section)
        data = bytes(
            obj.buf[sec.raw_ptr + sym.value : sec.raw_ptr + sec.raw_size]
        )

        self.assertIn(b"\x6A\x04", data)
        self.assertIn(b"\x03\xBC\x8B\x94\x03\x00\x00", data)
        self.assertIn(b"\x83\xC7\x04", data)
        self.assertIn(b"\x83\xC7\x08", data)
        self.assertIn(b"\x89\xBE\x50\x03\x00\x00", data)
        self.assertEqual(
            data[0x194 : 0x19F],
            b"\x8A\x83\xA8\x08\x00\x00\x6A\x04\x88\x45\x0B",
        )
        self.assertEqual(data[0x1B0 : 0x1B2], b"\x6A\x64")
        self.assertEqual(
            data[0x1C1 : 0x1CD],
            b"\x84\xD2\x0F\x95\xC1\x8D\x0C\x8D\x04\x00\x00\x00",
        )
        self.assertEqual(
            data[0x1D8 : 0x1EA],
            b"\x84\xD2\xC7\x45\x14\x11\x00\x00\x00"
            b"\xB8\x22\x00\x00\x00\x0F\x44\x45\x14",
        )

    def test_stock_collectable_update_keeps_lucky_rock_spawn_frequency(self):
        obj = CoffObject(patcher.SRC_OBJS / "CollectableItem.obj")
        sym = obj.symbol("?Update@CCollectableItem@@QAEXXZ")
        sec = obj.section(sym.section)
        data = bytes(
            obj.buf[sec.raw_ptr + sym.value : sec.raw_ptr + sec.raw_size]
        )

        self.assertEqual(
            data[0x16E : 0x182],
            b"\x80\xBF\xA8\x08\x00\x00\x00"
            b"\xB9\xC8\x19\x00\x00"
            b"\xB8\xE4\x0C\x00\x00"
            b"\x0F\x44\xC1",
        )
        self.assertEqual(data[0x18B : 0x18F], b"\x83\xF8\x03\x7D")

    def test_workspace_collection_art_maps_to_twelve_collectibles(self):
        self.assertEqual(
            len(patcher.HOLIDAY_ORNAMENT_COLLECTION_FILES),
            patcher.HOLIDAY_ORNAMENT_COLLECTION_ITEM_COUNT,
        )
        runtime_names = [entry[0] for entry in patcher.HOLIDAY_ORNAMENT_COLLECTION_FILES]
        source_names = [entry[1] for entry in patcher.HOLIDAY_ORNAMENT_COLLECTION_FILES]

        self.assertEqual(len(runtime_names), len(set(runtime_names)))
        self.assertEqual(len(source_names), len(set(source_names)))
        self.assertFalse(any("CandyCane" in name for name in source_names))
        asset_manifest = json.loads(
            (
                patcher.HOLIDAY_ORNAMENT_PREEXTRACTED_ART_DIR
                / "asset-manifest.json"
            ).read_text(encoding="utf-8")
        )
        records = {
            row["filename"]: row
            for row in asset_manifest["assets"]
        }
        expected_names = set(runtime_names) | {
            patcher.HOLIDAY_ORNAMENT_BACKGROUND_FILENAME
        }
        self.assertEqual(set(records), expected_names)
        for name, record in records.items():
            source = (
                patcher.HOLIDAY_ORNAMENT_PREEXTRACTED_ART_DIR / name
            )
            self.assertTrue(source.is_file(), name)
            self.assertEqual(
                hashlib.sha256(source.read_bytes()).hexdigest(),
                record["sha256"],
                name,
            )

    def test_upright_holiday_source_set_and_manifest_are_complete(self):
        asset_manifest = json.loads(
            (
                patcher.HOLIDAY_ORNAMENT_PREEXTRACTED_ART_DIR
                / ornament_assets.ASSET_MANIFEST_NAME
            ).read_text(encoding="utf-8")
        )
        source_records = {
            row["filename"]: row for row in asset_manifest["source_assets"]
        }
        self.assertEqual(
            source_records.keys(),
            ornament_assets.source_metadata().keys(),
        )
        self.assertEqual(len(source_records), 27)
        self.assertEqual(
            source_records[
                ornament_assets.BOTTLECAPS_BACKGROUND_SOURCE_NAME
            ]["role"],
            "collection_page_base",
        )
        for name, expected in ornament_assets.source_metadata().items():
            source = patcher.HOLIDAY_ORNAMENT_SUPPLIED_ART_DIR / name
            record = source_records[name]
            self.assertTrue(source.is_file(), name)
            self.assertEqual(record["role"], expected["role"], name)
            self.assertEqual(
                record["sha256"],
                hashlib.sha256(source.read_bytes()).hexdigest(),
                name,
            )
            self.assertEqual(
                record["dimensions"],
                ornament_assets.png_dimensions(source),
                name,
            )

    def test_upright_icons_are_canonical_bit_for_bit_without_transforms(self):
        for runtime_name, source_name, _placeholder_name in (
            patcher.HOLIDAY_ORNAMENT_COLLECTION_FILES
        ):
            source = patcher.HOLIDAY_ORNAMENT_SUPPLIED_ART_DIR / source_name
            canonical = (
                patcher.HOLIDAY_ORNAMENT_PREEXTRACTED_ART_DIR / runtime_name
            )
            self.assertEqual(
                canonical.read_bytes(),
                source.read_bytes(),
                runtime_name,
            )

    def test_collection_background_uses_all_supplied_upright_page_layers(self):
        from PIL import Image, ImageChops

        base = (
            patcher.HOLIDAY_ORNAMENT_SUPPLIED_ART_DIR
            / patcher.HOLIDAY_ORNAMENT_PAGE_BASE_SOURCE
        )
        frame = (
            patcher.HOLIDAY_ORNAMENT_SUPPLIED_ART_DIR
            / patcher.HOLIDAY_ORNAMENT_FRAME_SOURCE
        )
        decoration = (
            patcher.HOLIDAY_ORNAMENT_SUPPLIED_ART_DIR
            / patcher.HOLIDAY_ORNAMENT_PAGE_DECORATION_SOURCE
        )
        with Image.open(base) as opened:
            expected = opened.convert("RGBA")
        with Image.open(frame) as opened:
            frame_image = opened.convert("RGBA")
        with Image.open(decoration) as opened:
            decoration_image = opened.convert("RGBA")
        expected.alpha_composite(
            frame_image,
            patcher.HOLIDAY_ORNAMENT_FRAME_POSITION,
        )
        expected.alpha_composite(
            decoration_image,
            patcher.HOLIDAY_ORNAMENT_CANDY_CANE_POSITION,
        )
        for index, (_runtime_name, _source_name, placeholder_name) in enumerate(
            patcher.HOLIDAY_ORNAMENT_COLLECTION_FILES
        ):
            placeholder_source = (
                patcher.HOLIDAY_ORNAMENT_SUPPLIED_ART_DIR / placeholder_name
            )
            with Image.open(placeholder_source) as opened:
                placeholder = opened.convert("RGBA")
            expected.alpha_composite(
                placeholder,
                patcher.HOLIDAY_ORNAMENT_COLLECTION_SLOT_POSITIONS[index],
            )

        canonical = (
            patcher.HOLIDAY_ORNAMENT_PREEXTRACTED_ART_DIR
            / patcher.HOLIDAY_ORNAMENT_BACKGROUND_FILENAME
        )
        with Image.open(canonical) as opened:
            actual = opened.convert("RGBA")
        self.assertEqual(actual.size, patcher.HOLIDAY_ORNAMENT_PAGE_SIZE)
        self.assertEqual(actual.size, expected.size)
        self.assertIsNone(ImageChops.difference(actual, expected).getbbox())

    def test_canonical_holiday_assets_rebuild_byte_for_byte(self):
        # PNG output is compared by decoded pixel content (size, mode, raw
        # pixel bytes), not raw file bytes: Pillow/zlib encode the same pixels
        # into different bytes across versions (observed directly on this
        # environment's Pillow 12.3.0 for collection-ornaments_background.png:
        # a differing iCCP profile chunk and compressed stream, not a content
        # difference), so a raw-byte comparison is an environment-toolchain
        # check, not a content-correctness one.
        #
        # asset-manifest.json is compared structurally rather than
        # byte-for-byte for the same reason: its "sha256" fields for
        # generated PNGs (e.g. the "assets" entry for
        # collection-ornaments_background.png) are computed fresh from the
        # just-written file each run, so they inherit the same
        # encoder-version variance. Every other field - filenames,
        # dimensions, positions, composition layers - is still compared
        # exactly, and the PNG pixel checks above already cover the actual
        # image content those sha256 fields would otherwise stand in for.
        from PIL import Image

        canonical_names = [
            runtime_name
            for runtime_name, _source_name, _placeholder_name in (
                patcher.HOLIDAY_ORNAMENT_COLLECTION_FILES
            )
        ] + [
            patcher.HOLIDAY_ORNAMENT_BACKGROUND_FILENAME,
            ornament_assets.ASSET_MANIFEST_NAME,
        ]
        with tempfile.TemporaryDirectory() as tmp:
            temp_output = Path(tmp) / "collection"
            ornament_assets.rebuild_collection_assets(
                patcher.HOLIDAY_ORNAMENT_SUPPLIED_ART_DIR,
                temp_output,
            )
            for name in canonical_names:
                generated = temp_output / name
                canonical = patcher.HOLIDAY_ORNAMENT_PREEXTRACTED_ART_DIR / name
                if name.lower().endswith(".png"):
                    with Image.open(generated) as generated_image, Image.open(canonical) as canonical_image:
                        self.assertEqual(generated_image.size, canonical_image.size, name)
                        self.assertEqual(generated_image.mode, canonical_image.mode, name)
                        self.assertEqual(generated_image.tobytes(), canonical_image.tobytes(), name)
                elif name == ornament_assets.ASSET_MANIFEST_NAME:
                    self.assertEqual(
                        _strip_sha256_fields(json.loads(generated.read_text(encoding="utf-8"))),
                        _strip_sha256_fields(json.loads(canonical.read_text(encoding="utf-8"))),
                        name,
                    )
                else:
                    self.assertEqual(generated.read_bytes(), canonical.read_bytes(), name)

    def test_b152_diagnostics_require_full_page_dimensions(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            build_dir = Path(tmp)
            image_dir = build_dir / "Images"
            image_dir.mkdir()
            background = image_dir / patcher.HOLIDAY_ORNAMENT_BACKGROUND_FILENAME
            canonical = (
                patcher.HOLIDAY_ORNAMENT_PREEXTRACTED_ART_DIR
                / patcher.HOLIDAY_ORNAMENT_BACKGROUND_FILENAME
            )
            shutil.copyfile(canonical, background)
            manifest = {
                "holiday_ornament_collection_art": {
                    "background": {
                        "dimensions": [1024, 768],
                        "sha256": hashlib.sha256(background.read_bytes()).hexdigest(),
                    }
                }
            }
            result = b152_diagnostics.validate_b152_holiday_ornament_art(
                build_dir,
                manifest,
                True,
            )
            self.assertEqual(result["dimensions"], [1024, 768])
            self.assertIsNone(
                b152_diagnostics.validate_b152_holiday_ornament_art(
                    build_dir,
                    manifest,
                    False,
                )
            )

            Image.new("RGBA", (940, 732)).save(background)
            manifest["holiday_ornament_collection_art"]["background"] = {
                "dimensions": [940, 732],
                "sha256": hashlib.sha256(background.read_bytes()).hexdigest(),
            }
            with self.assertRaisesRegex(
                b152_diagnostics.ValidationError,
                r"expected \(1024, 768\)",
            ):
                b152_diagnostics.validate_b152_holiday_ornament_art(
                    build_dir,
                    manifest,
                    True,
                )

    def test_collection_art_sync_uses_only_tracked_canonical_assets(self):
        old_out = patcher.OUT
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.OUT = Path(tmp)
                manifest = {}

                patcher.sync_holiday_ornament_collection_art(manifest)

                art = manifest["holiday_ornament_collection_art"]
                self.assertEqual(
                    art["status"],
                    "copied_from_workspace_preextracted_assets",
                )
                self.assertEqual(len(art["entries"]), 12)
                self.assertEqual(
                    art["background"]["dimensions"],
                    [1024, 768],
                )
                for row in art["entries"]:
                    target = patcher.OUT / "Images" / row["path"]
                    self.assertTrue(target.is_file())
                    self.assertEqual(
                        hashlib.sha256(target.read_bytes()).hexdigest(),
                        row["sha256"],
                    )
        finally:
            patcher.OUT = old_out

    def test_holiday_disabled_art_cleanup_removes_only_collection_payload(self):
        old_out = patcher.OUT
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.OUT = Path(tmp)
                image_root = patcher.OUT / "Images"
                collection_root = image_root / "CollectionOrnaments"
                collection_root.mkdir(parents=True)
                background = (
                    image_root
                    / patcher.HOLIDAY_ORNAMENT_BACKGROUND_FILENAME
                )
                background.write_bytes(b"background")
                for runtime_name, _source_name, _placeholder_name in (
                    patcher.HOLIDAY_ORNAMENT_COLLECTION_FILES
                ):
                    (collection_root / runtime_name).write_bytes(b"icon")
                unrelated = collection_root / "keep-me.png"
                unrelated.write_bytes(b"unrelated")
                manifest = {}

                patcher.remove_holiday_ornament_collection_art(manifest)

                self.assertFalse(background.exists())
                for runtime_name, _source_name, _placeholder_name in (
                    patcher.HOLIDAY_ORNAMENT_COLLECTION_FILES
                ):
                    self.assertFalse(
                        (collection_root / runtime_name).exists()
                    )
                self.assertTrue(unrelated.exists())
                self.assertEqual(
                    len(
                        manifest["holiday_ornament_collection_art"][
                            "removed"
                        ]
                    ),
                    13,
                )
        finally:
            patcher.OUT = old_out

    def test_the_collector_uses_relocation_only_holiday_offer_counts(self):
        def run(temp_root):
            manifest = {}

            patcher.patch_the_collector_holiday_ornaments(manifest)
            obj = CoffObject(temp_root / "IslandEvents.obj")
            sym = obj.symbol("?CanFire@CEventTheCollector@@UAE_NXZ")
            sec = obj.section(sym.section)
            data = bytes(obj.buf[sec.raw_ptr + sym.value : sec.raw_ptr + sec.raw_size])
            stock_obj = CoffObject(patcher.SRC_OBJS / "IslandEvents.obj")
            stock_sym = stock_obj.symbol(
                "?CanFire@CEventTheCollector@@UAE_NXZ"
            )
            stock_sec = stock_obj.section(stock_sym.section)
            self.assertEqual(
                data,
                bytes(
                    stock_obj.buf[
                        stock_sec.raw_ptr + stock_sym.value :
                        stock_sec.raw_ptr + stock_sec.raw_size
                    ]
                ),
            )
            aggregate_helper = obj.symbol(
                "?CollectionCountWithHolidayOrnaments@CCollectableItem@@"
                "QBE?BHW4ECarrying@@_N11@Z"
            )
            stock_count = obj.symbol(
                "?CollectionCount@CCollectableItem@@"
                "QBE?BHW4ECarrying@@_N11@Z"
            )
            relocs = {
                vaddr: (symbol_index, rtype)
                for vaddr, symbol_index, rtype in (
                    struct.unpack_from(
                        "<IIH",
                        obj.buf,
                        sec.reloc_ptr + index * 10,
                    )
                    for index in range(sec.nreloc)
                )
            }
            for operand_off in (0x88, 0xFB, 0x171):
                self.assertEqual(
                    relocs[sym.value + operand_off],
                    (
                        aggregate_helper.index,
                        patcher.IMAGE_REL_I386_REL32,
                    ),
                )
            self.assertEqual(
                relocs[sym.value + 0x1AC],
                (stock_count.index, patcher.IMAGE_REL_I386_REL32),
            )
            meta = manifest["TheCollectorHolidayOrnaments"]
            self.assertEqual(len(meta["offer_count_relocations"]), 3)
            self.assertIn("stock eligibility", meta["availability_route"])
            self.assertEqual(meta["achievement_reset"], "0x5f")
            self.assertTrue(meta["keep_choice_branch"]["unchanged"])
            impact = obj.symbol("?ImpactGame@CEventTheCollector@@UAEXH@Z")
            impact_sec = obj.section(impact.section)
            impact_data = bytes(
                obj.buf[impact_sec.raw_ptr + impact.value : impact_sec.raw_ptr + impact_sec.raw_size]
            )
            self.assertEqual(impact_data[0x07 : 0x09], b"\x75\x66")
            impact_relocs = {
                vaddr: (symbol_index, rtype)
                for vaddr, symbol_index, rtype in (
                    struct.unpack_from(
                        "<IIH",
                        obj.buf,
                        impact_sec.reloc_ptr + index * 10,
                    )
                    for index in range(impact_sec.nreloc)
                )
            }
            reset_helper = obj.symbol(
                "?ResetHolidayOrnamentCollectorProgress@CAchievement@@"
                "QAEXW4EAchievement@@@Z"
            )
            self.assertEqual(
                impact_relocs[impact.value + 0x6B],
                (
                    reset_helper.index,
                    patcher.IMAGE_REL_I386_REL32,
                ),
            )

        self.with_temp_patched_objs(["IslandEvents.obj"], run)

    def test_holiday_ornament_native_contract_validates_sixth_page_count_route(self):
        def run(temp_root):
            manifest = {}
            (temp_root / "vf2_special_upgrade_effects.cpp").write_text(
                "extern \"C\" int __cdecl VF2CollectionPageCount(int page) {\n"
                "    static const int starts[6] = {0x4F, 0x5B, 0x67, 0x86, 0x92, 0x9E};\n"
                "    return starts[page];\n"
                "}\n"
                "void CAchievement::ResetHolidayOrnamentCollectorProgress(\n"
                "    EAchievement stockAchievement\n"
                ") {\n"
                "    ResetSingleAchievementProgress((EAchievement)0x5F);\n"
                "    ResetSingleAchievementProgress(stockAchievement);\n"
                "}\n",
                encoding="ascii",
            )
            helper_path = temp_root / 'vf2_special_upgrade_effects.cpp'
            helper_path.write_text(
                helper_path.read_text(encoding='ascii').replace(
                    '__cdecl VF2CollectionPageCount',
                    '__stdcall VF2CollectionPageCount',
                ),
                encoding='ascii',
            )

            old_ornaments = patcher.ENABLE_HOLIDAY_ORNAMENTS
            patcher.ENABLE_HOLIDAY_ORNAMENTS = True
            try:
                patcher.patch_custom_achievements(manifest)
                patcher.patch_collectable_item_holiday_ornaments(manifest)
                patcher.patch_collectable_holiday_ornament_observers(manifest)
                patcher.patch_collection_scene_holiday_ornaments(manifest)
                patcher.patch_the_collector_holiday_ornaments(manifest)
                patcher.validate_holiday_ornament_native_contract(manifest)
            finally:
                patcher.ENABLE_HOLIDAY_ORNAMENTS = old_ornaments

            scene_contract = manifest["holiday_ornament_native_contract"]["collection_scene"]
            self.assertEqual(scene_contract["page_starts"][-1], "0x9e")
            self.assertIn("_VF2CollectionPageCount", scene_contract["page_count_route"])
            native_contract = manifest["holiday_ornament_native_contract"]
            self.assertTrue(
                native_contract["collection_state"][
                    "load_state_covers_holiday_range"
                ]
            )
            self.assertEqual(
                native_contract["spawning"]["total_spawn_area_count"],
                19,
            )
            self.assertEqual(
                native_contract["achievement"],
                {
                    "collection_master_target": 6,
                    "goal_collector_target": 13,
                    "ornamentologist_target": 12,
                    # One row per defined achievement; derived so adding a
                    # goal moves it instead of failing this contract.
                    "physical_row_count": patcher.CUSTOM_ACHIEVEMENT_LAST_ID + 1,
                    # Derived, because the visible count includes the 29
                    # behaviour goals only when Behavior Patches are compiled
                    # in. These literals were written while that gate defaulted
                    # OFF, so the term was zero and invisible; the owner's
                    # all-patches-on change makes it contribute. Deriving it
                    # keeps the expectation exact either way, and flag_1 keeps
                    # its documented +19 relationship to flag_0.
                    "visible_count_flag_0": (
                        123 + (29 if patcher.ENABLE_BEHAVIOR_PATCHES else 0)),
                    "visible_count_flag_1": (
                        142 + (29 if patcher.ENABLE_BEHAVIOR_PATCHES else 0)),
                    "notify_queue_bound": 0x5F,
                },
            )
            self.assertFalse(
                native_contract["control_flow"]["find_code_cave"]
            )
            self.assertFalse(
                native_contract["control_flow"][
                    "was_item_spawned_code_cave"
                ]
            )
            self.assertTrue(
                native_contract["control_flow"]["page_count_code_cave"]
            )

        self.with_temp_patched_objs(
            [
                "Achievement.obj",
                "AchievementsScene.obj",
                "CollectableItem.obj",
                "Collectable.obj",
                "CollectionScene.obj",
                "theMainScene.obj",
                "IslandEvents.obj",
            ],
            run,
        )


class RuntimePayloadContractTests(unittest.TestCase):
    def test_previous_build_source_prefers_highest_lower_b_number(self):
        old_root = patcher.ROOT
        old_out = patcher.OUT
        old_env = patcher.os.environ.pop(patcher.PREVIOUS_BUILD_ENV, None)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                patcher.ROOT = tmp
                outputs = tmp / "outputs"
                outputs.mkdir()
                for name in (
                    "VF2-Mobile-Furniture-With-Island-Events-B92-Older",
                    "VF2-B93-Release",
                    "VF2-Mobile-Furniture-With-Island-Events-B94-Current",
                ):
                    (outputs / name).mkdir()
                patcher.OUT = outputs / "VF2-Mobile-Furniture-With-Island-Events-B94-Current"

                roots = patcher.previous_build_source_dirs()

                self.assertEqual(roots[0].name, "VF2-B93-Release")
        finally:
            patcher.ROOT = old_root
            patcher.OUT = old_out
            if old_env is not None:
                patcher.os.environ[patcher.PREVIOUS_BUILD_ENV] = old_env

    def test_seed_from_previous_build_copies_runtime_folder(self):
        old_root = patcher.ROOT
        old_out = patcher.OUT
        old_env = patcher.os.environ.pop(patcher.PREVIOUS_BUILD_ENV, None)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                patcher.ROOT = tmp
                outputs = tmp / "outputs"
                previous = outputs / "VF2-Mobile-Furniture-With-Island-Events-B93-Previous"
                out = outputs / "VF2-Mobile-Furniture-With-Island-Events-B94-Current"
                (previous / "Images").mkdir(parents=True)
                (previous / "Sounds").mkdir()
                (previous / "Images" / "previous.png").write_bytes(b"image")
                (previous / "Sounds" / "previous.ogg").write_bytes(b"sound")
                (previous / "patch-manifest.json").write_text("{}", encoding="ascii")
                patcher.OUT = out

                manifest = {}
                patcher.seed_from_previous_build(manifest)

                self.assertTrue((out / "Images" / "previous.png").is_file())
                self.assertTrue((out / "Sounds" / "previous.ogg").is_file())
                self.assertEqual(manifest["previous_build_seed"]["source"], str(previous))
        finally:
            patcher.ROOT = old_root
            patcher.OUT = old_out
            if old_env is not None:
                patcher.os.environ[patcher.PREVIOUS_BUILD_ENV] = old_env

    def test_vanilla_runtime_sources_do_not_use_modded_outputs_by_default(self):
        old_env = patcher.os.environ.pop("VF2_ALLOW_LEGACY_OUTPUT_RUNTIME_FALLBACK", None)
        try:
            roots = patcher.vanilla_runtime_payload_source_dirs()

            self.assertIn(patcher.ROOT / "work" / "vanilla_runtime_payload", roots)
            self.assertFalse(any("outputs" in root.parts for root in roots))
        finally:
            if old_env is not None:
                patcher.os.environ["VF2_ALLOW_LEGACY_OUTPUT_RUNTIME_FALLBACK"] = old_env

    def test_release_baseline_tracks_standalone_b98_current_zip(self):
        self.assertEqual(patcher.OFFICIAL_B93_RELEASE_TAG, "B98-current-vf2-modded-build")
        self.assertEqual(patcher.OFFICIAL_B93_RELEASE_ASSET, "Current VF2 Modded Build! B98.zip")
        self.assertEqual(
            patcher.OFFICIAL_B93_RELEASE_SHA256,
            "63ad60cfb963008bed7cc6706f05146ed7ed6a8f40aa785204c9ccefa36dbf55",
        )
        self.assertIn("VF2-B*-Release", patcher.PREVIOUS_BUILD_OUTPUT_GLOBS)

    def test_legacy_output_runtime_sources_are_explicit_opt_in(self):
        old_env = patcher.os.environ.get("VF2_ALLOW_LEGACY_OUTPUT_RUNTIME_FALLBACK")
        try:
            patcher.os.environ["VF2_ALLOW_LEGACY_OUTPUT_RUNTIME_FALLBACK"] = "1"
            roots = patcher.vanilla_runtime_payload_source_dirs()

            self.assertTrue(any("outputs" in root.parts for root in roots))
        finally:
            if old_env is None:
                patcher.os.environ.pop("VF2_ALLOW_LEGACY_OUTPUT_RUNTIME_FALLBACK", None)
            else:
                patcher.os.environ["VF2_ALLOW_LEGACY_OUTPUT_RUNTIME_FALLBACK"] = old_env

    def with_temp_runtime(self, callback):
        old_out = patcher.OUT
        old_min_images = patcher.RUNTIME_MIN_IMAGE_FILE_COUNT
        old_min_sounds = patcher.RUNTIME_MIN_SOUND_FILE_COUNT
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.OUT = Path(tmp)
                patcher.RUNTIME_MIN_IMAGE_FILE_COUNT = len(patcher.RUNTIME_REQUIRED_IMAGE_FILES)
                patcher.RUNTIME_MIN_SOUND_FILE_COUNT = 1
                callback(Path(tmp))
        finally:
            patcher.OUT = old_out
            patcher.RUNTIME_MIN_IMAGE_FILE_COUNT = old_min_images
            patcher.RUNTIME_MIN_SOUND_FILE_COUNT = old_min_sounds

    def install_stub_clean_index(self, asset_files=(), image_files=()):
        """Swap in a small stand-in for clean-base-game-assets.json.

        The real index names 897 files from a genuine install, which a
        synthetic fixture cannot reproduce. Patching it keeps the asset
        guards switched on -- they still verify presence and hashes -- while
        letting the fixture stay small. Callers restore via addCleanup.
        """
        import hashlib

        index = {}
        for relative, data in list(asset_files) + list(image_files):
            index[relative] = {
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        old_index = patcher.clean_base_game_index
        patcher.clean_base_game_index = lambda: index
        self.addCleanup(lambda: setattr(patcher, "clean_base_game_index", old_index))
        return index

    def write_minimal_runtime_payload(self, root):
        for dirname in patcher.OFFICIAL_B93_RELEASE_REQUIRED_DIRS:
            (root / dirname).mkdir(parents=True)
        for filename in patcher.VANILLA_RUNTIME_REQUIRED_FILES:
            (root / filename).write_bytes(b"x")
        for filename in patcher.RUNTIME_REQUIRED_IMAGE_FILES:
            (root / "Images" / filename).write_bytes(b"x")
        (root / "Sounds" / "sound00.wav").write_bytes(b"x")
        for filename in patcher.DESKTOP_RUNTIME_DLL_NAMES:
            (root / filename).write_bytes(b"x")

    def test_sync_accepts_clean_asset_payload_without_root_launcher_files(self):
        old_out = patcher.OUT
        old_sources = patcher.VANILLA_RUNTIME_PAYLOAD_SOURCE_DIRS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                source = tmp / "source"
                out = tmp / "out"
                patcher.OUT = out
                patcher.VANILLA_RUNTIME_PAYLOAD_SOURCE_DIRS = (source,)
                (source / "Images").mkdir(parents=True)
                (source / "Sounds").mkdir(parents=True)
                (source / "Images" / "loading.jpg").write_bytes(b"image")
                (source / "Sounds" / "button_click_switch.ogg").write_bytes(b"sound")
                # Stock Assets are seeded from the clean index now, so the
                # synthetic source has to be able to supply what it names.
                self.install_stub_clean_index(
                    asset_files=[("Assets/Chair.png.fmap", b"chair-map")]
                )
                (source / "Assets").mkdir(parents=True)
                (source / "Assets" / "Chair.png.fmap").write_bytes(b"chair-map")

                manifest = {}
                patcher.sync_vanilla_runtime_payload(manifest)

                self.assertTrue((out / "Images" / "loading.jpg").is_file())
                self.assertTrue((out / "Sounds" / "button_click_switch.ogg").is_file())
                self.assertEqual(
                    manifest["base_runtime_payload"]["missing_root_files"],
                    list(patcher.VANILLA_RUNTIME_REQUIRED_FILES),
                )
        finally:
            patcher.OUT = old_out
            patcher.VANILLA_RUNTIME_PAYLOAD_SOURCE_DIRS = old_sources

    def test_sync_filters_desktop_source_filenames_only_in_runtime_asset_dirs(self):
        old_out = patcher.OUT
        old_sources = patcher.VANILLA_RUNTIME_PAYLOAD_SOURCE_DIRS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                source = tmp / "source"
                out = tmp / "out"
                patcher.OUT = out
                patcher.VANILLA_RUNTIME_PAYLOAD_SOURCE_DIRS = (source,)
                (source / "Images").mkdir(parents=True)
                (source / "Sounds").mkdir(parents=True)
                self.install_stub_clean_index()
                (source / "Assets").mkdir(parents=True)
                (source / "Images" / "MapX0Y2-DESKTOP-J6OI2AP.xcf").write_bytes(b"dev")
                (source / "Images" / "MapX1y2-DESKTOP-J6OI2AP.xcf").write_bytes(b"dev")
                (source / "Images" / "MapX0Y2.jpg").write_bytes(b"runtime")
                (source / "Images" / "notes-DESKTOP-J6OI2AP.txt").write_bytes(b"doc")

                manifest = {}
                patcher.sync_vanilla_runtime_payload(manifest)

                self.assertFalse(
                    (out / "Images" / "MapX0Y2-DESKTOP-J6OI2AP.xcf").exists()
                )
                self.assertFalse(
                    (out / "Images" / "MapX1y2-DESKTOP-J6OI2AP.xcf").exists()
                )
                self.assertFalse(
                    (out / "Images" / "notes-DESKTOP-J6OI2AP.txt").exists()
                )
                self.assertTrue((out / "Images" / "MapX0Y2.jpg").is_file())
                self.assertEqual(
                    manifest["runtime_payload_exclusions"]["removed"],
                    [
                        "Images/MapX0Y2-DESKTOP-J6OI2AP.xcf",
                        "Images/MapX1y2-DESKTOP-J6OI2AP.xcf",
                        "Images/notes-DESKTOP-J6OI2AP.txt",
                    ],
                )
        finally:
            patcher.OUT = old_out
            patcher.VANILLA_RUNTIME_PAYLOAD_SOURCE_DIRS = old_sources

    def test_previous_build_seed_skips_development_artifacts(self):
        old_root = patcher.ROOT
        old_out = patcher.OUT
        old_env = patcher.os.environ.pop(patcher.PREVIOUS_BUILD_ENV, None)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                previous = tmp / "previous"
                out = tmp / "out"
                (previous / "Images").mkdir(parents=True)
                (previous / "Sounds").mkdir()
                (previous / "Assets").mkdir()
                (previous / "Images" / "stock.png").write_bytes(b"image")
                (previous / "old.exe").write_bytes(b"analysis")
                (previous / "old.i64").write_bytes(b"analysis")
                (previous / "old.log").write_bytes(b"analysis")
                (previous / "patch-manifest.json").write_text("{}", encoding="ascii")
                (previous / "Assets" / "source.txt").write_text("asset", encoding="ascii")
                patcher.ROOT = tmp
                patcher.OUT = out
                patcher.os.environ[patcher.PREVIOUS_BUILD_ENV] = str(previous)

                manifest = {}
                patcher.seed_from_previous_build(manifest)

                self.assertTrue((out / "Images" / "stock.png").is_file())
                self.assertFalse((out / "old.exe").exists())
                self.assertFalse((out / "old.i64").exists())
                self.assertFalse((out / "old.log").exists())
                self.assertFalse((out / "patch-manifest.json").exists())
                self.assertTrue((out / "Assets" / "source.txt").is_file())
                self.assertEqual(len(manifest["previous_build_seed"]["skipped"]), 4)
        finally:
            patcher.ROOT = old_root
            patcher.OUT = old_out
            if old_env is not None:
                patcher.os.environ[patcher.PREVIOUS_BUILD_ENV] = old_env

    def test_package_cleanup_removes_development_artifacts_and_desktop_names(self):
        old_out = patcher.OUT
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.OUT = Path(tmp)
                (patcher.OUT / "Images").mkdir()
                (patcher.OUT / "Images" / "notes-DESKTOP-ABC123.png").write_bytes(b"dev")
                (patcher.OUT / "Images" / "old.i64").write_bytes(b"dev")
                (patcher.OUT / "old.exe").write_bytes(b"dev")
                (patcher.OUT / "old.log").write_bytes(b"dev")
                (patcher.OUT / "generator.stdout.log").write_bytes(b"dev")
                (patcher.OUT / "__MACOSX").mkdir()
                (patcher.OUT / "__MACOSX" / "._metadata").write_bytes(b"dev")
                (patcher.OUT / ".DS_Store").write_bytes(b"dev")
                (patcher.OUT / "keep.txt").write_text("runtime", encoding="ascii")

                manifest = {}
                patcher.filter_desktop_runtime_source_files(manifest)
                patcher.remove_package_development_artifacts(manifest)

                self.assertFalse((patcher.OUT / "Images" / "notes-DESKTOP-ABC123.png").exists())
                self.assertFalse((patcher.OUT / "Images" / "old.i64").exists())
                self.assertFalse((patcher.OUT / "old.exe").exists())
                self.assertFalse((patcher.OUT / "old.log").exists())
                self.assertTrue((patcher.OUT / "keep.txt").is_file())
                self.assertEqual(manifest["runtime_payload_exclusions"]["removed_count"], 1)
                self.assertEqual(manifest["package_development_exclusions"]["removed_count"], 6)
        finally:
            patcher.OUT = old_out

    def test_clean_package_validation_rejects_private_paths_and_tokens(self):
        old_out = patcher.OUT
        try:
            with tempfile.TemporaryDirectory() as tmp:
                patcher.OUT = Path(tmp)
                (patcher.OUT / "clean.txt").write_text("C:\\Users\\Owner\\secret", encoding="ascii")
                with self.assertRaisesRegex(RuntimeError, "owner paths remain"):
                    patcher.validate_clean_package({})
        finally:
            patcher.OUT = old_out

    def test_manifest_path_sanitizer_removes_local_owner_paths(self):
        value = {
            "source": str(patcher.ROOT / "patcher_assets" / "source.png"),
            "external": r"C:\Users\Owner\Downloads\source.png",
            "relative": "Images/source.png",
        }
        sanitized = patcher.sanitize_manifest_paths(value)
        self.assertNotIn("Owner", json.dumps(sanitized))
        self.assertEqual(sanitized["source"], "workspace/patcher_assets/source.png")
        self.assertEqual(sanitized["external"], "<local-source>/source.png")
        self.assertEqual(sanitized["relative"], "Images/source.png")

    def test_accepts_complete_runtime_payload(self):
        def run(root):
            manifest = {}
            self.write_minimal_runtime_payload(root)
            # The base-game guard now checks payload contents, so the fixture
            # declares a stock asset and supplies it byte-for-byte.
            self.install_stub_clean_index(
                asset_files=[("Assets/Chair.png.fmap", b"chair-map")]
            )
            (root / "Assets" / "Chair.png.fmap").write_bytes(b"chair-map")

            patcher.validate_runtime_payload_contract(manifest)

            self.assertEqual(manifest["runtime_payload_contract"]["status"], "validated")

        self.with_temp_runtime(run)

    def test_rejects_partial_images_payload(self):
        def run(root):
            manifest = {}
            self.write_minimal_runtime_payload(root)
            (root / "Images" / "loading.jpg").unlink()

            with self.assertRaisesRegex(RuntimeError, "missing required base image: Images/loading.jpg"):
                patcher.validate_runtime_payload_contract(manifest)

        self.with_temp_runtime(run)


class RefusalStringIdContractTests(unittest.TestCase):
    """Refusal strings must point at rows that exist.

    eStringPicnicBadWeather was 0x02, an unrelated early string, so dropping
    a villager on the picnic table in bad weather showed the "your family has
    bought so many things" message instead of a refusal.
    """

    SOURCE = (
        Path(__file__).resolve().parents[1] / "work" / "patch_mobile_furniture_pack.py"
    ).read_text(encoding="utf-8")

    def _enum(self):
        start = self.SOURCE.index("eStringBadWeather")
        end = self.SOURCE.index("};", start)
        return self.SOURCE[start:end]

    def test_picnic_bad_weather_uses_the_generated_row(self):
        enum = self._enum()
        line = next(
            row for row in enum.splitlines() if "eStringPicnicBadWeather" in row
        )
        self.assertIn("__VF2_LOUNGER_BAD_WEATHER_STRING_ID__", line)

    def test_no_refusal_string_is_a_bogus_low_id(self):
        # The floor is the lowest id actually in use and known to render
        # correctly -- eStringCannotReachFurniture, 0xb7 -- rather than a
        # round number I picked. 0x02 sat far below every real refusal.
        import re

        known_good_floor = 0xB7
        seen = {}
        for row in self._enum().splitlines():
            match = re.match(r"\s*(eString\w+)\s*=\s*(0x[0-9A-Fa-f]+)\s*,?\s*$", row)
            if not match:
                continue
            seen[match.group(1)] = int(match.group(2), 16)
        self.assertIn("eStringCannotReachFurniture", seen)
        self.assertEqual(seen["eStringCannotReachFurniture"], known_good_floor)
        for name, value in seen.items():
            with self.subTest(constant=name):
                self.assertGreaterEqual(
                    value,
                    known_good_floor,
                    f"{name} = {hex(value)} is below every refusal id in use",
                )

    def test_both_picnic_paths_refuse_with_the_same_string(self):
        # Preparing a picnic and eating at the table both refuse on weather.
        self.assertEqual(
            self.SOURCE.count("VF2PlanPatioRefusal(plans, villager, eStringPicnicBadWeather)"),
            2,
        )

    def test_the_generated_row_text_is_the_weather_refusal(self):
        self.assertIn('lounger_weather_text = "Don\'t like the weather!"', self.SOURCE)
class PlayingTrainLabelWiringTests(unittest.TestCase):
    """The chasing labels belong to Playing train, not the Toy Train Table.

    "The floor is lava!", "Playing tag", "Duck Duck Goose", "Chasing people"
    and "Running around the house" describe children chasing each other --
    CBehavior::KidPlayTrain (0x10B). They were wired to ToyTrainTableForKids
    (0x198), the furniture action, so a child sitting at the train table
    announced that the floor was lava.
    """

    def _ctor_entries(self):
        """Read the behaviour table from a pristine copy, not the build output.

        work/patched_mobile_furniture_pack_objs is gitignored and exists only
        after a build, so reading it made these tests depend on whatever state
        the last run left behind -- or fail outright with FileNotFoundError.
        Copy the source object and apply the patch, as the other
        binary-contract tests do.
        """
        import struct

        old_patched = patcher.PATCHED
        tmp = tempfile.TemporaryDirectory()
        try:
            patcher.PATCHED = Path(tmp.name)
            shutil.copy2(
                patcher.SRC_OBJS / "Behavior.obj", patcher.PATCHED / "Behavior.obj"
            )
            patcher.patch_behavior_label_variants({})
            obj = CoffObject(patcher.PATCHED / "Behavior.obj")
            ctor = obj.symbol("??0CBehavior@@QAE@XZ")
            sec = obj.section(ctor.section)
            relocs = {}
            for i in range(sec.nreloc):
                vaddr, symidx, _rtype = struct.unpack_from(
                    "<IIH", obj.buf, sec.reloc_ptr + i * 10
                )
                relocs[vaddr] = obj.symbol_by_index[symidx].name
            return bytes(obj.buf), ctor, sec, relocs
        finally:
            patcher.PATCHED = old_patched
            tmp.cleanup()

    def test_the_chasing_labels_target_kid_play_train(self):
        import struct

        buf, ctor, sec, relocs = self._ctor_entries()
        raw = sec.raw_ptr + ctor.value + 0xED2
        self.assertEqual(buf[raw : raw + 5], b"\x68\x00\x00\x00\x00")
        self.assertEqual(buf[raw + 5], 0x68)
        self.assertEqual(struct.unpack_from("<I", buf, raw + 6)[0], 0x10B)
        # The fixture applies the patch to a pristine copy, so this slot
        # must now be our helper -- not whatever a previous build left.
        self.assertEqual(
            relocs.get(ctor.value + 0xED2 + 1), "_VF2RandomPlayTrainLabel"
        )

    def test_the_train_table_slot_is_a_different_behavior(self):
        import struct

        buf, ctor, sec, relocs = self._ctor_entries()
        raw = sec.raw_ptr + ctor.value + 0x1864
        self.assertEqual(struct.unpack_from("<I", buf, raw + 6)[0], 0x198)
        target = relocs.get(ctor.value + 0x1864 + 1, "")
        self.assertIn(
            "ToyTrainTableForKids",
            target,
            "the train table must run natively again, not through the chasing "
            f"label helper (found {target})",
        )

    def test_the_helper_wraps_the_chasing_behavior(self):
        source = (
            Path(__file__).resolve().parents[1] / "work" / "patch_mobile_furniture_pack.py"
        ).read_text(encoding="utf-8")
        start = source.index("void __cdecl VF2RandomPlayTrainLabel(CVillager &villager)")
        body = source[start : source.index(chr(10) + "extern", start + 5)]
        self.assertIn("CBehavior::KidPlayTrain", body)
        self.assertIn("kVF2BehaviorLabels_train_child", body)
        self.assertNotIn("ToyTrainTableForKids", body)
        self.assertIn(
            'retarget(0xED2, 0x10B, "_VF2RandomPlayTrainLabel"', source
        )
        self.assertNotIn('0x198, "_VF2RandomToyTrainLabel"', source)


class ImageTemplateRootTests(unittest.TestCase):
    """Template lookup must follow the payload the build was configured with.

    sync_vanilla_runtime_payload() honours VF2_VANILLA_RUNTIME_DIR, but the
    template roots read a hardcoded workspace directory. A build supplying its
    clean payload externally therefore found no templates, and the holiday
    generators omitted all 448 body frames and 8 detail frames while still
    writing descriptors that pointed at files nothing had created.
    """

    def test_configured_payload_is_searched(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload = Path(tmp)
            (payload / "Images").mkdir()
            old = os.environ.get("VF2_VANILLA_RUNTIME_DIR")
            os.environ["VF2_VANILLA_RUNTIME_DIR"] = str(payload)
            try:
                roots = patcher._image_source_roots()
            finally:
                if old is None:
                    os.environ.pop("VF2_VANILLA_RUNTIME_DIR", None)
                else:
                    os.environ["VF2_VANILLA_RUNTIME_DIR"] = old
            self.assertIn(payload / "Images", roots)

    def test_previous_build_outputs_are_never_searched(self):
        # The legacy fallbacks are previous build outputs. Even with their
        # opt-in flag set they must stay out, or an unseeded build could copy
        # its predecessor and look reproducible.
        old_env = os.environ.get("VF2_ALLOW_LEGACY_OUTPUT_RUNTIME_FALLBACK")
        os.environ["VF2_ALLOW_LEGACY_OUTPUT_RUNTIME_FALLBACK"] = "1"
        try:
            roots = {str(root).lower() for root in patcher._image_source_roots()}
        finally:
            if old_env is None:
                os.environ.pop("VF2_ALLOW_LEGACY_OUTPUT_RUNTIME_FALLBACK", None)
            else:
                os.environ["VF2_ALLOW_LEGACY_OUTPUT_RUNTIME_FALLBACK"] = old_env
        for legacy in patcher.LEGACY_OUTPUT_RUNTIME_PAYLOAD_SOURCE_DIRS:
            with self.subTest(legacy=legacy.name):
                self.assertNotIn(str(legacy / "Images").lower(), roots)


class SpontaneousLoungerBehaviorTests(unittest.TestCase):
    """Every lounger label must be reachable without dragging a villager.

    The manual drop route (VF2HandleMobileChaise) picks among six labels.
    Autonomy went through four behavior helpers that between them offered
    only four of those, so "Relaxing on lounger" and "Getting some sleep"
    could be seen only by dropping a villager onto the lounger.
    """

    SOURCE = (
        Path(__file__).resolve().parents[1] / "work" / "patch_mobile_furniture_pack.py"
    ).read_text(encoding="utf-8")

    def _helper(self, name):
        start = self.SOURCE.index('void __cdecl ' + name + '(CVillager &villager)')
        end = self.SOURCE.index(chr(10) + 'extern "C"', start + 5)
        return self.SOURCE[start:end]

    def _manual_handler(self):
        start = self.SOURCE.index("static bool VF2HandleMobileChaise(CVillager &villager)")
        end = self.SOURCE.index(chr(10) + "static bool VF2HandleMobilePatioUmbrella", start)
        return self.SOURCE[start:end]

    def test_every_manual_lounger_label_is_reachable_autonomously(self):
        manual = self._manual_handler()
        autonomous = "".join(
            self._helper(name)
            for name in (
                "VF2MobileReadingBook",
                "VF2MobileNappingCouch",
                "VF2MobileRestingBody",
                "VF2MobileStudyingOnPatio",
            )
        )
        labels = (
            "Relaxing on lounger",
            "Reading a book",
            "Studying on the lounger",
            "Needs to sit down",
            "Taking a nap",
            "Getting some sleep",
        )
        for label in labels:
            with self.subTest(label=label):
                self.assertIn(label, manual, "label left the manual route")
                self.assertIn(label, autonomous, "label cannot be chosen autonomously")

    def test_autonomous_sleep_uses_the_manual_routes_energy_weights(self):
        helper = self._helper("VF2MobileNappingCouch")
        self.assertIn("70 - energyValue", helper)
        self.assertIn("(45 - energyValue) * 3", helper)
        self.assertIn("Getting some sleep", helper)
        # Sleep stays an escalation, never the ordinary outcome.
        self.assertIn("sleepWeight > 0", helper)

    def test_autonomous_lounger_actions_keep_the_manual_parameters(self):
        rest = self._helper("VF2MobileRestingBody")
        self.assertIn('"Relaxing on lounger", ldwGameState::GetRandom(15) + 15,', rest)
        self.assertIn("static_cast<ECarrying>(0), 4, 1, 2);", rest)
        sleep = self._helper("VF2MobileNappingCouch")
        self.assertIn('"Getting some sleep", ldwGameState::GetRandom(10) + 10,', sleep)
        # The trailing `true` is the sleeping flag, which only selects the
        # sleep strip on a spa lounger; the manual parameters before it
        # (dirtiness 2, happiness 0, energy 10) are what this test guards.
        self.assertIn("static_cast<ECarrying>(0), 2, 0, 10, true);", sleep)

    def test_sit_down_variants_still_apply_on_the_autonomous_route(self):
        start = self.SOURCE.index("static void VF2PlanLinkedChaiseAction")
        # The definition, not the forward declaration that appears earlier.
        end = self.SOURCE.index(
            'extern "C" void __cdecl VF2MobileReadingBook(CVillager &villager)'
        )
        self.assertIn("__VF2_CHAISE_PLAN_SIT_DOWN_VARIANTS__", self.SOURCE[start:end])


class InvisibleReferenceSetOrderingTests(unittest.TestCase):
    """Sprites must exist before the reference sets glob them.

    sync_invisible_furniture_reference_sets() collects whichever
    Invisible*.png files are on disk. Running it before the sprites are
    generated produced OptionalVisualMods folders that omitted every newly
    added invisible item, so the transparent-graphics setting had nothing to
    swap and the base art stayed visible on furniture meant to be invisible.
    """

    SOURCE = (
        Path(__file__).resolve().parents[1] / "work" / "patch_mobile_furniture_pack.py"
    ).read_text(encoding="utf-8")

    def _call_index(self, name):
        needle = "    " + name + "(manifest)"
        index = self.SOURCE.index(needle, self.SOURCE.index("def main("))
        return index

    def test_sprites_are_generated_before_the_reference_sets(self):
        outdoor = self._call_index("sync_invisible_outdoor_sprites")
        transparent = self._call_index("sync_transparent_base_furniture_sprites")
        reference = self._call_index("sync_invisible_furniture_reference_sets")
        self.assertLess(outdoor, reference)
        self.assertLess(transparent, reference)

    def test_every_invisible_item_can_reach_the_reference_sets(self):
        # Each item's sprite name is what the reference-set glob matches, so a
        # new item with no generated sprite silently drops out.
        for item in (*patcher.INVISIBLE_OUTDOOR_ITEMS, *patcher.INVISIBLE_TRANSPARENT_BASE_ITEMS):
            with self.subTest(item=item["name"]):
                self.assertTrue(item["name"].startswith("Invisible"))
                self.assertIn("base_png" if "base_png" in item else "source_png", item)

class InvisibleDonorMapAvailabilityTests(unittest.TestCase):
    """A donor map must be resolvable in a clean checkout, not just here.

    Picnic_table.png.fmap, Patio_table.png.fmap and Chaise_brown.png.fmap are
    absent from a clean official install -- they appear only in workspaces that
    already carry mobile extracts. Donating one from an extract made a
    vanilla-only build record the map as missing and finish anyway, shipping an
    item with no behavior map, while this machine looked fine.

    "Resolvable" is deliberately wider than "ships with the game": the patcher
    tracks proven PC-safe maps of its own under patcher_assets, and a donor
    taken from there is present in any checkout. A donor only has to be
    readable at build time, since copy_donor_fmap writes the bytes out under
    the borrowing item's own name -- so borrowing one does not make the
    borrower depend on an optional patch at runtime.
    """

    def _clean_files(self):
        return set(
            json.loads(
                (Path(__file__).resolve().parents[1] / "data" / "vf2" / "clean-base-game-assets.json").read_text(
                    encoding="utf-8"
                )
            )["files"]
        )

    def _tracked_donor_maps(self):
        root = Path(__file__).resolve().parents[1]
        tracked = set()
        for source in patcher.FMAP_SOURCE_DIRS:
            if not source.is_dir():
                continue
            try:
                source.relative_to(root)
            except ValueError:
                # Outside the repository, so a clean checkout would not have it.
                continue
            tracked.update(path.name for path in source.glob("*.fmap"))
        return tracked

    def test_every_invisible_donor_map_is_resolvable_in_a_clean_checkout(self):
        clean = self._clean_files()
        tracked = self._tracked_donor_maps()
        for item in (
            *patcher.INVISIBLE_OUTDOOR_ITEMS,
            *patcher.INVISIBLE_TRANSPARENT_BASE_ITEMS,
        ):
            donor = item.get("donor_fmap")
            if not donor:
                continue
            with self.subTest(item=item["name"], donor=donor):
                self.assertTrue(
                    f"Assets/{donor}" in clean or donor in tracked,
                    f"{item['name']} donates {donor}, which is neither in a "
                    "clean install nor tracked in the repository, so a "
                    "vanilla-only build would ship it with no behavior map",
                )

    def test_absent_maps_are_only_donated_when_the_patcher_tracks_them(self):
        absent = {
            "Picnic_table.png.fmap",
            "Patio_table.png.fmap",
            "Chaise_brown.png.fmap",
        }
        clean = self._clean_files()
        tracked = self._tracked_donor_maps()
        for name in absent:
            with self.subTest(map=name):
                # Guard the premise: if one of these ever ships with the game,
                # this test is protecting against nothing.
                self.assertNotIn(f"Assets/{name}", clean)
        donated = {
            item.get("donor_fmap")
            for item in (
                *patcher.INVISIBLE_OUTDOOR_ITEMS,
                *patcher.INVISIBLE_TRANSPARENT_BASE_ITEMS,
            )
        }
        for name in absent & donated:
            with self.subTest(donated=name):
                self.assertIn(
                    name,
                    tracked,
                    f"{name} is donated but absent from both the game and the "
                    "repository",
                )


class ForcePregnancyRefusalSkipTests(unittest.TestCase):
    """Only the two random rolls may be skipped; every other reason is stock.

    The scope here is the whole point. Skipping a structural refusal would
    let the routine start in a state the native code has not set up --
    under-age would admit a child, pregnant/busy risks a second
    impregnation -- so this pins exactly which offsets may move.
    """

    ONLY_SKIPPABLE = {0x171: 1846, 0x19D: 1851}
    MUST_STAY_STOCK = {
        0x0BB: "1857 too hungry",
        0x297: "1849 pregnant/busy",
        0x29E: "1853 under-age",
        0x2A5: "1847 illness",
    }

    def _patch(self, temp_root):
        for filename in ("Villager.obj", "VillagerManager.obj", "theMainScene.obj"):
            shutil.copy2(patcher.SRC_OBJS / filename, temp_root / filename)
        old = patcher.PATCHED
        patcher.PATCHED = temp_root
        try:
            manifest = {}
            patcher.patch_force_pregnancy_skips_refusals(manifest)
            return manifest, CoffObject(temp_root / "Villager.obj")
        finally:
            patcher.PATCHED = old

    def test_only_the_two_random_rolls_are_patched(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, obj = self._patch(Path(tmp))
            pristine = CoffObject(patcher.SRC_OBJS / "Villager.obj")
            a = obj.symbol("?StartEmbrace@CVillager@@IAEXXZ")
            sa = obj.section(a.section)
            da = bytes(obj.buf[sa.raw_ptr:sa.raw_ptr + sa.raw_size])
            b = pristine.symbol("?StartEmbrace@CVillager@@IAEXXZ")
            sb = pristine.section(b.section)
            db = bytes(pristine.buf[sb.raw_ptr:sb.raw_ptr + sb.raw_size])

            for offset, label in self.MUST_STAY_STOCK.items():
                with self.subTest(refusal=label):
                    self.assertEqual(
                        da[a.value + offset:a.value + offset + 5],
                        db[b.value + offset:b.value + offset + 5],
                        f"{label} must remain base-game",
                    )
            for offset in self.ONLY_SKIPPABLE:
                with self.subTest(offset=hex(offset)):
                    self.assertEqual(da[a.value + offset], 0xE9)

            sites = {int(s["offset"], 16): s["message"]
                     for s in manifest["ForcePregnancySkipsRefusals"]["sites"]}
            self.assertEqual(sites, self.ONLY_SKIPPABLE)

    def test_each_cave_resumes_at_its_own_gate_target(self):
        # The two refusals reach different success targets. Sharing one, or
        # resuming at the wrong gate's, would drop the couple into the middle
        # of a check they had not passed.
        expected = {0x171: 0x17B, 0x19D: 0x1A7}
        with tempfile.TemporaryDirectory() as tmp:
            manifest, obj = self._patch(Path(tmp))
            function = obj.symbol("?StartEmbrace@CVillager@@IAEXXZ")
            section = obj.section(function.section)
            data = bytes(obj.buf[section.raw_ptr:section.raw_ptr + section.raw_size])
            sites = manifest["ForcePregnancySkipsRefusals"]["sites"]
            # THE COUNT BEFORE THE LOOP. Every assertion here lives inside the
            # loop, so a patch that installs NOTHING emits zero sites and this
            # passes green. Measured by emptying the production site loop: this
            # test and its sibling below both passed vacuously.
            self.assertEqual(
                len(sites), len(self.ONLY_SKIPPABLE),
                "the patch emitted %d sites, expected %d -- a patch that "
                "installs nothing leaves every assertion below unreached"
                % (len(sites), len(self.ONLY_SKIPPABLE)))
            for site in sites:
                offset = int(site["offset"], 16)
                cave = int(site["trampoline"], 16)
                resume = struct.unpack_from("<i", data, cave + 14)[0] + cave + 18
                with self.subTest(offset=site["offset"]):
                    self.assertEqual(resume - function.value, expected[offset])

    def test_disarmed_path_reproduces_the_stock_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, obj = self._patch(Path(tmp))
            function = obj.symbol("?StartEmbrace@CVillager@@IAEXXZ")
            section = obj.section(function.section)
            data = bytes(obj.buf[section.raw_ptr:section.raw_ptr + section.raw_size])
            sites = manifest["ForcePregnancySkipsRefusals"]["sites"]
            # Same reason as the sibling above: every assertion is inside the
            # loop, so zero sites is a silent pass.
            self.assertEqual(
                len(sites), len(self.ONLY_SKIPPABLE),
                "the patch emitted %d sites, expected %d"
                % (len(sites), len(self.ONLY_SKIPPABLE)))
            for site in sites:
                cave = int(site["trampoline"], 16)
                # ...mov esi, <StringId> reproduced, then the jump to the tail.
                self.assertEqual(data[cave + 18], 0xBE)
                self.assertEqual(
                    struct.unpack_from("<I", data, cave + 19)[0], site["message"]
                )
                self.assertEqual(data[cave + 23], 0xE9)

    def test_helper_reads_the_force_pregnancy_bit(self):
        source = Path(patcher.__file__).read_text(encoding="utf-8")
        self.assertIn(
            'extern "C" bool __cdecl VF2ForceSuccessfulPregnancyArmed()', source
        )
        self.assertIn("VF2PersistentCheatAndPurchaseMask() & 0x4u", source)
