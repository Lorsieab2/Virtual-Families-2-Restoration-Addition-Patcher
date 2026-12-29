import hashlib
import re
import sys
import tempfile
import unittest
import zipfile
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "work"))
import verify_offline_bundle_zip as verifier

verifier_test_pattern = re.compile(r"^VF2-B(\d+)(?:\.(\d+))?-Release\.zip$")


RELEASE_ZIP_PATTERN = re.compile(r"^VF2-B(\d+)(?:\.(\d+))?-Release\.zip$")


def newest_release_zip():
    """The highest-numbered release ZIP present locally, if any.

    This used to point at one B161 archive that is not in the repository, so
    the gate failed for everyone regardless of correctness. It then briefly
    picked by modification time, which identifies the most recently copied
    file rather than the newest release -- downloading B173 after B174 would
    have left the current artifact unchecked. Ordering is by parsed release
    number, with point releases (B155.5) sorting after their base.

    And only the CURRENT release's ZIP -- the one the newest committed identities file names: today's verifier holds
    today's contract (its required runners, its records), which an older release kept in outputs/ (the release build
    hard-links B179..B211 there for the gate) rightly does not meet. With the current release's ZIP not built yet,
    the newest older one is no evidence about this tree: None, and the tests that need a ZIP skip.
    """
    best = None
    for path in (ROOT / "outputs").glob("VF2-B*-Release.zip"):
        match = RELEASE_ZIP_PATTERN.match(path.name)
        if not match:
            continue
        key = (int(match.group(1)), int(match.group(2) or 0))
        if best is None or key > best[0]:
            best = (key, path)
    current = newest_identities_on_disk()
    if best is None or current is None:
        return best[1] if best else None
    label = re.match(r"^release-identities-B(\d+)(?:\.(\d+))?\.json$", current.name)
    if best[0] != (int(label.group(1)), int(label.group(2) or 0)):
        return None
    return best[1]


def newest_release_identities():
    """Return the independent identities for the release selected above."""
    archive = newest_release_zip()
    if archive is None:
        return None
    match = RELEASE_ZIP_PATTERN.match(archive.name)
    if match is None:
        return None
    point = f".{match.group(2)}" if match.group(2) else ""
    return ROOT / "data" / "vf2" / f"release-identities-B{match.group(1)}{point}.json"


def newest_identities_on_disk():
    """The highest-numbered identities file committed to the repo.

    The contract test below checks the shape of an identities file, not its
    agreement with any archive, so tying it to a release ZIP would silence it
    entirely in a clean checkout -- outputs/ is gitignored, so there is never
    an archive there in CI. Pick by parsed release number for the same reason
    newest_release_zip does.
    """
    best = None
    for path in (ROOT / "data" / "vf2").glob("release-identities-B*.json"):
        match = re.match(r"^release-identities-B(\d+)(?:\.(\d+))?\.json$", path.name)
        if not match:
            continue
        key = (int(match.group(1)), int(match.group(2) or 0))
        if best is None or key > best[0]:
            best = (key, path)
    return best[1] if best else None


def contract_size_for(archive):
    """How many executable variants *that* archive is supposed to carry.

    outputs/ may retain B174 or B176, which correctly shipped 19
    combinations.  Comparing whatever archive happens to be newest against
    today's matrix makes these release-oriented tests fail on a perfectly
    valid retained release, so the contract comes from that release's own
    tracked identities file when one exists.
    """
    identities = newest_release_identities()
    if identities is not None and identities.is_file():
        return len(json.loads(identities.read_text(encoding="utf-8-sig"))["variants"])
    return len(verifier.EXECUTABLE_VARIANT_REQUIREMENTS)



class OfflineBundleZipVerifierTests(unittest.TestCase):
    def test_summary_zip_field_uses_archive_input_not_asset_path(self):
        source = (ROOT / "work" / "verify_offline_bundle_zip.py").read_text(encoding="utf-8")
        self.assertIn('"zip": str(archive_path)', source)

    def test_sound_routes_count_unique_authenticated_executable_identities(self):
        source = (ROOT / "work" / "verify_offline_bundle_zip.py").read_text(encoding="utf-8")
        self.assertIn("len(variants) != len(exe_hashes)", source)
        self.assertNotIn("len(variants) != len(EXECUTABLE_VARIANTS)", source)

    def test_candidate_zero_record_contract_matches_present_feature_records(self):
        self.assertNotIn("island_events", verifier.ABSENT_ZERO_RECORD_SETTINGS)
        self.assertNotIn("holiday_ornaments_collection", verifier.ABSENT_ZERO_RECORD_SETTINGS)
        self.assertNotIn("behavior_patches", verifier.ABSENT_ZERO_RECORD_SETTINGS)
        self.assertNotIn("store_scroll_bar", verifier.ABSENT_ZERO_RECORD_SETTINGS)

    def test_verifier_requires_final_all_enabled_native_overlay(self):
        # The contract is the toggle combination, not a release's filename.
        requires = frozenset({
            "core_executable",
            "behavior_patches",
            "cheat_upgrades",
            "holiday_ornaments_collection",
            "island_events",
            "mobile_renovations",
        })
        self.assertIn(requires, verifier.EXECUTABLE_VARIANT_REQUIREMENTS)
        # Derived from the matrix, not restated here: a hardcoded count made
        # this test fail the moment the matrix gained the 13 Mobile Renovations
        # combinations it had never built.
        matrix = json.loads(
            (ROOT / "data" / "vf2" / "build-matrix-toggles.json").read_text(
                encoding="utf-8-sig"
            )
        )
        self.assertEqual(
            len(verifier.EXECUTABLE_VARIANT_REQUIREMENTS),
            len({
                frozenset(
                    {"core_executable"}
                    | {
                        {"holiday_ornaments": "holiday_ornaments_collection"}.get(k, k)
                        for k, v in variant.items()
                        if k not in ("name", "ai_generated_bathroom2")
                        and isinstance(v, bool)
                        and v
                    }
                )
                for variant in matrix["variants"]
            }),
        )
        # No release name may leak back into the contract, or the verifier
        # starts failing every release after that one again. The contract is
        # now derived from the matrix rather than written out as a literal, so
        # the region to police is the derivation itself.
        source = (ROOT / "work" / "verify_offline_bundle_zip.py").read_text(encoding="utf-8")
        derivation = source.split("def _matrix_variant_requirements", 1)[1].split(
            "\n\n\n", 1
        )[0]
        self.assertNotRegex(derivation, r"B\d+")
        self.assertNotIn(".exe", derivation)
        # And the contract must not be a hand-written literal again.
        self.assertIn(
            "EXECUTABLE_VARIANT_REQUIREMENTS = _matrix_variant_requirements()", source
        )

    def test_shipped_release_has_no_executable_hash_collisions(self):
        # Confirms the release actually on disk does not carry the B162 defect
        # (two different requires sets sharing one payload hash). The check now
        # runs against real manifest records rather than a frozen table.
        archive = newest_release_zip()
        if archive is None:
            self.skipTest("no release ZIP present in outputs/")
        with zipfile.ZipFile(archive) as zipped:
            root = zipped.namelist()[0].split("/", 1)[0]
            # In the patcher files folder from the B204 update on; at the top before it.
            base, _ = verifier._bundle_layout(set(zipped.namelist()), root, False)
            manifest = json.loads(zipped.read(f"{base}/manifest.json"))
        records = [
            record
            for record in manifest["asset_patches"]
            if str(record.get("source_path", "")).lower().endswith(".exe")
        ]
        # The archive's own contract, not today's matrix: a retained B174 or
        # B176 correctly carries 19 and must stay testable.
        self.assertEqual(len(records), contract_size_for(archive))
        verifier._reject_executable_variant_hash_collisions(records)

    def test_rejects_two_requires_sets_sharing_one_executable_hash(self):
        # Reproduces the B162 defect at the level of the EXECUTABLE_VARIANTS
        # contract this verifier checks archives against: the
        # core_executable-only baseline and the Final All-Enabled Native
        # overlay must never resolve to the same payload hash.
        same_hash = "a" * 64
        records = [
            {
                "source_path": "payload/core.exe",
                "source_sha256": same_hash,
                "requires": ["core_executable"],
            },
            {
                "source_path": "payload/final-all-enabled.exe",
                "source_sha256": same_hash,
                "requires": [
                    "core_executable", "island_events", "cheat_upgrades",
                    "holiday_ornaments_collection", "behavior_patches",
                    "mobile_renovations",
                ],
            },
        ]
        with self.assertRaisesRegex(ValueError, "share one payload hash"):
            verifier._reject_executable_variant_hash_collisions(records)

        # Distinct hashes for distinct requires sets must not raise.
        records_ok = [dict(records[0], source_sha256="b" * 64), records[1]]
        verifier._reject_executable_variant_hash_collisions(records_ok)

    def test_shipped_release_passes_all_contract_gates(self):
        archive = newest_release_zip()
        if archive is None:
            self.skipTest("no release ZIP present in outputs/")
        identities = newest_release_identities()
        result = verifier.verify_archive(
            archive,
            identities if identities is not None and identities.is_file() else None,
        )
        self.assertEqual(result["executable_variants"], contract_size_for(archive))
        self.assertEqual(result["renovation_assets"], 35)
        self.assertEqual(result["sound_assets"], 67)
        self.assertEqual(result["sound_restores"], 63)
        self.assertEqual(result["sound_removals"], 4)
        self.assertEqual(result["sound_routes"], 4)

    def test_release_selection_prefers_highest_number_not_newest_file(self):
        # Modification time identifies the most recently copied file, not the
        # newest release: downloading B173 after B174 must not leave the
        # current artifact unchecked.
        import re as _re
        names = ["VF2-B99-Release.zip", "VF2-B174-Release.zip", "VF2-B155.5-Release.zip"]
        keys = []
        for name in names:
            m = verifier_test_pattern.match(name)
            keys.append(((int(m.group(1)), int(m.group(2) or 0)), name))
        self.assertEqual(max(keys)[1], "VF2-B174-Release.zip")
        # A point release sorts above its own base.
        self.assertGreater((155, 5), (155, 0))

    def test_apply_runner_pattern_accepts_point_releases(self):
        # The exporter's own grammar is B\d+(?:\.\d+)? and B155.5 shipped.
        self.assertTrue(verifier.APPLY_RUNNER_PATTERN.match("Apply_B174_Patcher.bat"))
        self.assertTrue(verifier.APPLY_RUNNER_PATTERN.match("Apply_B174.5_Patcher.bat"))
        self.assertFalse(verifier.APPLY_RUNNER_PATTERN.match("Apply_Patcher.bat"))
        self.assertFalse(verifier.APPLY_RUNNER_PATTERN.match("Apply_B174_Patcher.bat.txt"))

    def test_identities_authenticate_variants_against_an_independent_source(self):
        archive = newest_release_zip()
        identities = newest_release_identities()
        if archive is None or not identities.is_file():
            self.skipTest("no release ZIP or identities file present")

        # Without identities the executables are only self-consistent, and the
        # summary has to say so rather than implying authentication.
        plain = verifier.verify_archive(archive)
        self.assertFalse(plain["variant_identities_authenticated"])

        authenticated = verifier.verify_archive(archive, identities)
        self.assertTrue(authenticated["variant_identities_authenticated"])

        # Swapping two combinations' compiled identities is exactly the defect
        # a self-consistency check cannot see, so it must fail.
        payload = json.loads(identities.read_text(encoding="utf-8"))
        first, second = payload["variants"][0], payload["variants"][-1]
        first["sha256"], second["sha256"] = second["sha256"], first["sha256"]
        first["size"], second["size"] = second["size"], first["size"]
        tmp = tempfile.TemporaryDirectory()
        try:
            swapped = Path(tmp.name) / "swapped.json"
            swapped.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not the binary the build compiled"):
                verifier.verify_archive(archive, swapped)
        finally:
            tmp.cleanup()

    def test_short_identities_cannot_authenticate_a_full_archive(self):
        """Dropping a variant must still fail -- now caught against the archive.

        _load_variant_identities no longer rejects a short file outright,
        because a retained older release legitimately pins fewer combinations
        than today's matrix builds.  The guarantee moved rather than went
        away: a short identities file no longer describes the archive in front
        of it, so verify_archive fails on the count.  Completeness of a *new*
        release is asserted by work/gate_release_zip.py.
        """
        identities = newest_release_identities()
        if identities is None or not identities.is_file():
            identities = newest_identities_on_disk()
        if identities is None or not identities.is_file():
            self.skipTest("no identities file present")
        archive = newest_release_zip()
        if archive is None or not archive.is_file():
            self.skipTest("no release archive present")
        payload = json.loads(identities.read_text(encoding="utf-8-sig"))
        payload["variants"] = payload["variants"][:-1]
        tmp = tempfile.TemporaryDirectory()
        try:
            short = Path(tmp.name) / "short.json"
            short.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "executable variants, found"):
                verifier.verify_archive(archive, short)
        finally:
            tmp.cleanup()

    def test_retained_older_release_verifies_against_its_own_contract(self):
        """A finished release keeps the contract it shipped with.

        B174, B174.1 and B176 each correctly shipped the 19 combinations that
        existed when they were built.  Deriving the contract globally from
        today's 32-combination matrix reported every retained archive as
        broken, which is both wrong and the fastest way to teach people that a
        failing verifier is normal.
        """
        identities_dir = ROOT / "data" / "vf2"
        historical = sorted(
            path
            for path in identities_dir.glob("release-identities-B*.json")
            if len(json.loads(path.read_text(encoding="utf-8-sig"))["variants"])
            < len(verifier.EXECUTABLE_VARIANT_REQUIREMENTS)
        )
        if not historical:
            self.skipTest("no pre-32-variant identities file is tracked")
        for path in historical:
            with self.subTest(identities=path.name):
                loaded = verifier._load_variant_identities(path)
                shipped = len(json.loads(path.read_text(encoding="utf-8-sig"))["variants"])
                self.assertEqual(len(loaded), shipped)
                self.assertLess(len(loaded), len(verifier.EXECUTABLE_VARIANT_REQUIREMENTS))
                # Every combination it pins must still be one the matrix can
                # build, so a hand-edited file cannot invent one and pass.
                self.assertTrue(set(loaded) <= verifier.EXECUTABLE_VARIANT_REQUIREMENTS)

    def test_identities_naming_a_combination_the_matrix_cannot_build_fail_closed(self):
        tmp = tempfile.TemporaryDirectory()
        try:
            path = Path(tmp.name) / "identities.json"
            path.write_text(
                json.dumps(
                    {
                        "variants": [
                            {
                                "requires": ["core_executable", "not_a_real_toggle"],
                                "sha256": "0" * 64,
                                "size": 1,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "never builds"):
                verifier._load_variant_identities(path)
        finally:
            tmp.cleanup()

    def _unsafe_archive(self, names):
        tmp = tempfile.TemporaryDirectory()
        path = Path(tmp.name) / "safe.zip"
        with zipfile.ZipFile(path, "w") as zipped:
            for name in names:
                zipped.writestr(name, b"x")
        return tmp, path

    def test_rejects_unsafe_or_noncanonical_inventory_before_manifest(self):
        for names in (("safe/manifest.json", "../escape"), ("safe/manifest.json", "other/file"), ("safe/manifest.json", "SAFE/MANIFEST.JSON")):
            with self.subTest(names=names):
                tmp, path = self._unsafe_archive(names)
                try:
                    with self.assertRaises(ValueError):
                        verifier.verify_archive(path)
                finally:
                    tmp.cleanup()

    def test_explicit_path_is_required_and_missing_archive_fails_closed(self):
        with self.assertRaises(ValueError):
            verifier.verify_archive(ROOT / "outputs" / "does-not-exist.zip")

    def test_malformed_manifest_types_fail_closed(self):
        malformed_values = (
            {"target_files": [None]},
            {"target_files": [], "settings": [None]},
            {"target_files": [], "settings": [{"id": []}]},
            {"target_files": [], "settings": [], "asset_patches": [{"requires": None}], "post_asset_patches": []},
        )
        for manifest in malformed_values:
            with self.subTest(manifest=manifest):
                tmp = tempfile.TemporaryDirectory()
                try:
                    path = Path(tmp.name) / "safe.zip"
                    with zipfile.ZipFile(path, "w") as zipped:
                        zipped.writestr("safe/manifest.json", json.dumps(manifest))
                    with self.assertRaises(ValueError):
                        verifier.verify_archive(path)
                finally:
                    tmp.cleanup()

    def test_archive_contract_resolves_from_its_own_release_label(self):
        """A retained archive verifies even when no identities file is passed.

        Otherwise the current matrix is applied to a release that predates it
        and every retained B174/B176 ZIP reports as broken.
        """
        identities_dir = ROOT / "data" / "vf2"
        seen = 0
        for path in sorted(identities_dir.glob("release-identities-B*.json")):
            label = path.stem.replace("release-identities-", "")
            shipped = len(json.loads(path.read_text(encoding="utf-8-sig"))["variants"])
            with self.subTest(release=label):
                resolved = verifier._tracked_contract_for(f"VF2-{label}-Release")
                self.assertIsNotNone(resolved)
                self.assertEqual(len(resolved), shipped)
                seen += 1
        self.assertTrue(seen, "no tracked release identities files found")

    def test_releases_predating_identity_files_keep_their_contract(self):
        """B161-B173 shipped before per-release identity files existed.

        Without a recorded historical contract, verifying one of those
        retained archives falls through to the current matrix and rejects its
        valid 19 executable records.
        """
        historical = json.loads(
            (ROOT / "data" / "vf2" / "historical-release-contracts.json").read_text(
                encoding="utf-8-sig"
            )
        )
        expected = len(historical["combinations"])
        self.assertEqual(expected, 19)
        for label in ("B161", "B165", "B172", "B173"):
            with self.subTest(release=label):
                resolved = verifier._tracked_contract_for(f"VF2-{label}-Release")
                self.assertIsNotNone(resolved)
                self.assertEqual(len(resolved), expected)
                self.assertTrue(resolved <= verifier.EXECUTABLE_VARIANT_REQUIREMENTS)

    def test_historical_contract_matches_the_earliest_tracked_identities(self):
        """Its provenance, asserted rather than trusted.

        The recorded historical combinations are the contract B174, B174.1 and
        B176 all shipped; if that stops being true the recorded table is wrong.
        """
        historical = {
            frozenset(entry)
            for entry in json.loads(
                (ROOT / "data" / "vf2" / "historical-release-contracts.json").read_text(
                    encoding="utf-8-sig"
                )
            )["combinations"]
        }
        for label in ("B174", "B174.1", "B176"):
            path = ROOT / "data" / "vf2" / f"release-identities-{label}.json"
            if not path.is_file():
                continue
            with self.subTest(release=label):
                shipped = {
                    frozenset(entry["requires"])
                    for entry in json.loads(path.read_text(encoding="utf-8-sig"))["variants"]
                }
                self.assertEqual(shipped, historical)

    def test_release_label_ordering(self):
        self.assertLess(verifier._release_sort_key("B174"), verifier._release_sort_key("B174.1"))
        self.assertLess(verifier._release_sort_key("B174.1"), verifier._release_sort_key("B176"))
        self.assertLess(verifier._release_sort_key("B99"), verifier._release_sort_key("B161"))
        for bad in ("", "junk", "174", "B", "Bx"):
            with self.subTest(label=bad):
                with self.assertRaises(ValueError):
                    verifier._release_sort_key(bad)

    def test_unknown_or_malformed_root_falls_back_to_the_matrix(self):
        for root in ("VF2-B999-Release", "junk", "", "VF2--Release"):
            with self.subTest(root=root):
                self.assertIsNone(verifier._tracked_contract_for(root))

    def test_advertised_gate_path_rejects_a_truncated_release(self):
        """--require-identities must be as strict as gate_release_zip.py.

        Both this tool's help and export_release_bundle.py advertise
        --require-identities as the release gate.  A bundle and an identities
        file that omit the same valid combination agree with each other, so
        without a completeness check the advertised path authenticates a
        truncated release and only the separate gate catches it.
        """
        archive = newest_release_zip()
        identities = newest_release_identities()
        if archive is None or identities is None or not identities.is_file():
            self.skipTest("no release ZIP or identities file present")
        shipped = json.loads(identities.read_text(encoding="utf-8-sig"))
        if len(shipped["variants"]) != len(verifier.EXECUTABLE_VARIANT_REQUIREMENTS):
            self.skipTest("newest release is not a complete build")

        # Sanity: the untruncated release passes the advertised path.
        verifier.verify_archive(archive, identities, require_complete=True)

        payload = dict(shipped, variants=shipped["variants"][:-1])
        tmp = tempfile.TemporaryDirectory()
        try:
            short = Path(tmp.name) / "short.json"
            short.write_text(json.dumps(payload), encoding="utf-8")
            # Without completeness this is only caught by the archive count.
            with self.assertRaises(ValueError):
                verifier.verify_archive(archive, short)
            # The advertised gate must name the real problem.
            with self.assertRaisesRegex(ValueError, "every combination the matrix builds"):
                verifier.verify_archive(archive, short, require_complete=True)
        finally:
            tmp.cleanup()

    def test_require_identities_sets_completeness_on_the_cli(self):
        source = Path(verifier.__file__).read_text(encoding="utf-8")
        self.assertIn("require_complete=args.require_identities", source)


SYNTH_ROOT = "VF2-B999-Release"
SOUND_ROUTES = ("beaker", "Child3", "Child7", "Child8")
FLAG_RAW_POINTER = 0x100
PREG_RAW_POINTER = 0x1C0


def _synthetic_exe(marker: int) -> bytes:
    """A minimal PE with one .vf2mort section and the four sound route names."""
    data = bytearray(0x400)
    data[0:2] = b"MZ"
    data[0x3C:0x40] = (0x40).to_bytes(4, "little")
    data[0x40:0x44] = b"PE\0\0"
    data[0x44:0x46] = (0x14C).to_bytes(2, "little")
    data[0x46:0x48] = (2).to_bytes(2, "little")  # two sections
    # SizeOfOptionalHeader stays 0, so the section table follows at 0x58.
    for slot, (name, raw_pointer, raw_size) in enumerate((
        (b".vf2mort", FLAG_RAW_POINTER, 0x80),  # zero padding after the flag
        (b".vf2preg", PREG_RAW_POINTER, 0x20),
    )):
        section = bytearray(40)
        section[0:8] = name
        section[8:12] = (1).to_bytes(4, "little")  # virtual size
        section[16:20] = raw_size.to_bytes(4, "little")
        section[20:24] = raw_pointer.to_bytes(4, "little")
        data[0x58 + 40 * slot:0x58 + 40 * (slot + 1)] = section
    for index, route in enumerate(SOUND_ROUTES):
        text = (route + ".wav").encode("ascii")
        data[0x200 + 0x20 * index:0x200 + 0x20 * index + len(text)] = text
    data[0x3F0:0x3F4] = marker.to_bytes(4, "little")
    return bytes(data)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _record(path: str, data: bytes, requires: list, files: dict, **extra) -> dict:
    source = f"payload/{path}"
    files[source] = data
    row = {
        "file_path": path,
        "source_path": source,
        "source_sha256": _sha(data),
        "source_size": len(data),
        "requires": requires,
    }
    row.update(extra)
    return row


def _synthetic_bundle():
    """(files, manifest, exe bytes by hash) for a release meeting every contract."""
    files: dict[str, bytes] = {}
    assets = []
    exe_hashes = []
    exe_bytes = {}
    for marker, requires in enumerate(sorted(verifier.EXECUTABLE_VARIANT_REQUIREMENTS, key=sorted)):
        data = _synthetic_exe(marker)
        name = "Virtual Families 2 - Modded %02d.exe" % marker
        assets.append(_record(
            name, data, sorted(requires), files,
            output_file_path="Virtual Families 2 - Modded B999.exe",
            expected_target_sha256=verifier.TARGET_SHA256,
            expected_target_size=verifier.TARGET_SIZE,
        ))
        exe_hashes.append(_sha(data))
        exe_bytes[_sha(data)] = data
    for index in range(35):
        assets.append(_record(
            f"Images/MobileRenovations/r{index:02d}.png", b"PNG renovation %d" % index,
            ["core_executable", "mobile_renovations"], files, remove_when_disabled=True,
        ))
    for index in range(63):
        row = _record(
            f"Sounds/s{index:02d}.ogg", b"OggS mobile %d" % index,
            ["core_executable", "mobile_sound_assets"], files,
        )
        restore = f"payload/Original/s{index:02d}.ogg"
        files[restore] = b"OggS stock %d" % index
        row.update(
            restore_source_path=restore,
            restore_source_sha256=_sha(files[restore]),
            restore_source_size=len(files[restore]),
        )
        assets.append(row)
    for route in SOUND_ROUTES:
        assets.append(_record(
            f"Sounds/{route}.ogg", b"OggS route " + route.encode(),
            ["core_executable", "mobile_sound_assets"], files, remove_when_disabled=True,
        ))
    assets.append(_record("Assets/Wreath1.png.fmap", b"holiday fmap", ["holiday_furniture"], files))
    assets.append(_record("Assets/Wreath2.png.fmap", b"second holiday fmap", ["holiday_furniture"], files))
    song = _record("Sounds/menu.ogg", b"OggS song mod", ["optional_song_mods"], files)
    files["payload/Original/menu.ogg"] = b"OggS stock menu"
    song.update(
        restore_source_path="payload/Original/menu.ogg",
        restore_source_sha256=_sha(files["payload/Original/menu.ogg"]),
        restore_source_size=len(files["payload/Original/menu.ogg"]),
    )
    assets.append(song)
    assets.append(_record("Images/cheat_add_coins.png", b"cheat icon", ["core_executable", "cheat_upgrades"], files))
    posts = []
    for index, route in enumerate(SOUND_ROUTES):
        posts.append({
            "file_path": "Virtual Families 2 - Modded B999.exe",
            "requires": ["core_executable", "mobile_sound_assets"],
            "variants": [
                {
                    "asset_sha256": sha,
                    "offset": hex(0x200 + 0x20 * index),
                    "expected_asset_bytes": (route + ".wav").encode().hex(),
                    "replacement_bytes": (route + ".ogg").encode().hex(),
                    "note": f"Enable mobile sound route {route}.wav -> {route}.ogg.",
                }
                for sha in exe_hashes
            ],
        })
    posts.append({
        "file_path": "Virtual Families 2 - Modded B999.exe",
        "requires": ["core_executable", "older_villager_mortality"],
        "note": "Exact-SHA runtime toggle for Older Villager Mortality Curve (.vf2mort).",
        "variants": [
            {
                "asset_sha256": sha,
                "offset": hex(FLAG_RAW_POINTER),
                "expected_asset_bytes": "00",
                "replacement_bytes": "01",
            }
            for sha in exe_hashes
        ],
    })
    posts.append({
        "file_path": "Virtual Families 2 - Modded B999.exe",
        "requires": ["core_executable", "allow_older_pregnancies"],
        "note": "Exact-SHA runtime toggle for Allow Older Pregnancies (.vf2preg).",
        "variants": [
            {
                "asset_sha256": sha,
                "offset": hex(PREG_RAW_POINTER),
                "expected_asset_bytes": "00",
                "replacement_bytes": "01",
            }
            for sha in exe_hashes
        ],
    })
    setting_ids = sorted({req for row in assets + posts for req in row["requires"]})
    runners = sorted(verifier.REQUIRED_RUNNERS | {"Apply_B999_Patcher.bat", "README-B999-PATCHER.txt"})
    for name in runners + ["Transparency Log.txt"]:
        files[name] = b"runner " + name.encode()
    manifest = {
        "target_files": [{
            "path": "Virtual Families 2.exe",
            "sha256": verifier.TARGET_SHA256,
            "size": verifier.TARGET_SIZE,
        }],
        "settings": [{"id": setting_id} for setting_id in setting_ids],
        "asset_patches": assets,
        "post_asset_patches": posts,
        "export_summary": {
            "native_core_settings": [],
            "runner_files": runners,
            "transparency_log": "Transparency Log.txt",
        },
    }
    return files, manifest, exe_bytes


def _write_bundle(directory: Path, files: dict, manifest: dict) -> Path:
    path = directory / f"{SYNTH_ROOT}.zip"
    with zipfile.ZipFile(path, "w") as zipped:
        zipped.writestr(f"{SYNTH_ROOT}/manifest.json", json.dumps(manifest))
        for name, data in files.items():
            zipped.writestr(f"{SYNTH_ROOT}/{name}", data)
    return path


class EveryRecordIsVerifiedTests(unittest.TestCase):
    """A corrupted archive the player's patcher refuses must not pass.

    Before this, the verifier checked the executables, the 35 renovation PNGs,
    No AI Icons and the 67 sounds, and nothing else: against the published
    B196 archive, deleting or corrupting a holiday fmap, a behaviour fmap, an
    ornament PNG, a cheat icon or a Bathroom 2 PNG, dropping 27 of the 28
    holiday fmap records, moving the .vf2mort offset 0x40 bytes, or deleting
    offline_vf2_patcher_gui.py all printed RELEASE GATE PASSED.

    Each case mutates a synthetic release that passes every contract, and
    asserts the mutation landed before asserting the verifier rejects it.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.files, self.manifest, self.exe_bytes = _synthetic_bundle()

    def tearDown(self):
        self._tmp.cleanup()

    def verify(self):
        return verifier.verify_archive(_write_bundle(self.dir, self.files, self.manifest))

    def record(self, file_path):
        return next(r for r in self.manifest["asset_patches"] if r["file_path"] == file_path)

    def test_the_synthetic_release_passes(self):
        summary = self.verify()
        self.assertEqual(summary["executable_variants"], len(verifier.EXECUTABLE_VARIANT_REQUIREMENTS))

    def _with_runner_written_setting(self):
        """The synthetic release plus More Events: a runner-written setting with the Custom Events record it needs."""
        self.manifest["asset_patches"].append(_record(
            "Virtual Families 2 Patcher/vf2customevents_b200.dll", b"MZ custom events",
            ["core_executable", "custom_events"], self.files))
        self.manifest["settings"] += [{"id": "custom_events"}, {"id": "more_events"}]
        runner, lines, _through = verifier.RUNNER_WRITTEN_SETTINGS["more_events"]
        self.files[runner] = "\n".join(lines + verifier.RUNNER_WRITTEN_CODE["more_events"]).encode()
        return runner, lines

    def test_a_runner_written_setting_fails_when_nothing_acts_on_it(self):
        runner, _lines = self._with_runner_written_setting()
        whole = self.files[runner]
        for line in verifier.RUNNER_WRITTEN_CODE["more_events"]:
            with self.subTest(line):
                self.files[runner] = whole.replace(line.encode(), b"")
                self.assertNotEqual(self.files[runner], whole)
                with self.assertRaisesRegex(ValueError, "does not act on it"):
                    self.verify()

    def test_the_real_runner_carries_every_line_the_verifier_asks_for(self):
        self.assertEqual(set(verifier.RUNNER_WRITTEN_CODE), set(verifier.RUNNER_WRITTEN_SETTINGS))
        for setting, (runner, lines, _through) in verifier.RUNNER_WRITTEN_SETTINGS.items():
            for name, wanted in ((runner, lines), ("offline_vf2_patcher.py", verifier.RUNNER_WRITTEN_CODE[setting])):
                text = (ROOT / "work" / name).read_text(encoding="utf-8")
                for line in wanted:
                    with self.subTest(setting=setting, line=line):
                        self.assertIn(line, text)

    def test_a_runner_written_setting_passes_when_the_runner_carries_it(self):
        self._with_runner_written_setting()
        self.verify()

    def test_a_runner_written_setting_fails_without_its_runner_lines(self):
        runner, lines = self._with_runner_written_setting()
        before = self.files[runner]
        self.files[runner] = before.replace(lines[-1].encode(), b"")
        self.assertNotEqual(self.files[runner], before)
        with self.assertRaisesRegex(ValueError, "runner-written setting more_events"):
            self.verify()

    def test_a_runner_written_setting_fails_without_the_record_it_works_through(self):
        self._with_runner_written_setting()
        before = len(self.manifest["asset_patches"])
        self.manifest["asset_patches"] = [r for r in self.manifest["asset_patches"]
                                          if "custom_events" not in r["requires"]]
        self.assertEqual(len(self.manifest["asset_patches"]), before - 1)
        with self.assertRaisesRegex(ValueError, "works through custom_events"):
            self.verify()

    def test_an_unlisted_setting_with_no_record_still_fails(self):
        self.manifest["settings"].append({"id": "a_setting_nobody_wrote"})
        with self.assertRaisesRegex(ValueError, "no reachable asset/post record"):
            self.verify()

    def test_a_missing_non_executable_source_fails(self):
        for path in ("Assets/Wreath1.png.fmap", "Images/cheat_add_coins.png"):
            with self.subTest(path=path):
                files = dict(self.files)
                source = self.record(path)["source_path"]
                del files[source]
                self.assertNotIn(source, files)
                with self.assertRaisesRegex(ValueError, "missing from ZIP"):
                    verifier.verify_archive(_write_bundle(self.dir, files, self.manifest))

    def test_a_corrupted_non_executable_source_fails(self):
        source = self.record("Assets/Wreath1.png.fmap")["source_path"]
        before = self.files[source]
        self.files[source] = bytes([before[0] ^ 0xFF]) + before[1:]
        self.assertNotEqual(self.files[source], before)
        self.assertEqual(len(self.files[source]), len(before))
        with self.assertRaisesRegex(ValueError, "SHA-256 does not match"):
            self.verify()

    def test_a_truncated_source_fails_on_size(self):
        source = self.record("Images/cheat_add_coins.png")["source_path"]
        self.files[source] = self.files[source][:-1]
        with self.assertRaisesRegex(ValueError, "size does not match"):
            self.verify()

    def test_a_corrupted_restore_source_fails(self):
        row = self.record("Sounds/menu.ogg")
        restore = row["restore_source_path"]
        self.files[restore] = self.files[restore] + b"!"
        with self.assertRaisesRegex(ValueError, "restore"):
            self.verify()

    def test_an_incomplete_restore_identity_fails(self):
        row = self.record("Sounds/menu.ogg")
        del row["restore_source_sha256"]
        with self.assertRaisesRegex(ValueError, "incomplete restore identity"):
            self.verify()

    def test_dropped_records_whose_files_remain_fail(self):
        before = len(self.manifest["asset_patches"])
        self.manifest["asset_patches"] = [
            r for r in self.manifest["asset_patches"] if r["file_path"] != "Assets/Wreath1.png.fmap"
        ]
        self.assertEqual(len(self.manifest["asset_patches"]), before - 1)
        with self.assertRaisesRegex(ValueError, "referenced by no asset record"):
            self.verify()

    def test_a_stray_payload_file_fails(self):
        self.files["payload/debug_notes.txt"] = b"stray notes"
        with self.assertRaisesRegex(ValueError, "referenced by no asset record"):
            self.verify()

    def test_a_runtime_flag_offset_off_its_section_fails(self):
        post = next(p for p in self.manifest["post_asset_patches"] if "older_villager_mortality" in p["requires"])
        variant = post["variants"][0]
        variant["offset"] = hex(FLAG_RAW_POINTER + 0x40)
        # The moved offset still reads 00 -- section padding -- which is
        # exactly why a byte comparison alone would let it through.
        self.assertEqual(self.exe_bytes[variant["asset_sha256"]][FLAG_RAW_POINTER + 0x40], 0)
        with self.assertRaisesRegex(ValueError, "is not the .vf2mort raw pointer"):
            self.verify()

    def test_a_runtime_flag_record_must_name_its_section(self):
        post = next(p for p in self.manifest["post_asset_patches"] if "older_villager_mortality" in p["requires"])
        post["note"] = "Exact-SHA runtime toggle for Older Villager Mortality Curve."
        with self.assertRaisesRegex(ValueError, "does not name exactly one .vf2 runtime-flag section"):
            self.verify()

    def test_a_post_record_missing_one_executable_fails(self):
        post = next(p for p in self.manifest["post_asset_patches"] if "older_villager_mortality" in p["requires"])
        count = len(post["variants"])
        post["variants"] = post["variants"][1:]
        self.assertEqual(len(post["variants"]), count - 1)
        with self.assertRaisesRegex(ValueError, "do not cover exactly the shipped executables"):
            self.verify()

    def test_a_post_record_whose_bytes_are_not_at_its_offset_fails(self):
        post = self.manifest["post_asset_patches"][0]
        post["variants"][0]["offset"] = hex(int(post["variants"][0]["offset"], 16) + 1)
        with self.assertRaisesRegex(ValueError, "expected bytes are not at"):
            self.verify()

    def test_a_missing_runner_member_fails(self):
        for name in ("offline_vf2_patcher_gui.py", "README-B999-PATCHER.txt", "Transparency Log.txt"):
            with self.subTest(name=name):
                files = dict(self.files)
                del files[name]
                self.assertNotIn(name, files)
                with self.assertRaisesRegex(ValueError, "missing from ZIP"):
                    verifier.verify_archive(_write_bundle(self.dir, files, self.manifest))

    def test_a_post_record_must_target_the_executable_output(self):
        for bad in (None, "Images/cheat_add_coins.png", "Virtual Families 2.exe"):
            with self.subTest(file_path=bad):
                files, manifest, _ = _synthetic_bundle()
                post = manifest["post_asset_patches"][-1]
                if bad is None:
                    del post["file_path"]
                    self.assertNotIn("file_path", post)
                else:
                    post["file_path"] = bad
                with self.assertRaisesRegex(ValueError, "not the executable output"):
                    verifier.verify_archive(_write_bundle(self.dir, files, manifest))

    def test_a_runtime_flag_must_enable_with_exactly_01(self):
        for replacement in ("00", "02", "ff"):
            with self.subTest(replacement=replacement):
                files, manifest, _ = _synthetic_bundle()
                post = next(p for p in manifest["post_asset_patches"] if "older_villager_mortality" in p["requires"])
                post["variants"][0]["replacement_bytes"] = replacement
                with self.assertRaisesRegex(ValueError, "must replace the one-byte 00 default with 01"):
                    verifier.verify_archive(_write_bundle(self.dir, files, manifest))

    def _flag(self, manifest, setting):
        return next(p for p in manifest["post_asset_patches"] if setting in p["requires"])

    def test_a_duplicated_runtime_flag_record_fails(self):
        posts = self.manifest["post_asset_patches"]
        count = len(posts)
        posts.append(json.loads(json.dumps(self._flag(self.manifest, "older_villager_mortality"))))
        self.assertEqual(len(posts), count + 1)
        with self.assertRaisesRegex(ValueError, "overlaps post-asset record"):
            self.verify()

    def test_a_second_record_for_the_same_bytes_fails(self):
        # Same section, different (unknown to the gate) wording: still two
        # writes to one byte, which the patcher refuses at install.
        second = json.loads(json.dumps(self._flag(self.manifest, "older_villager_mortality")))
        second["note"] = "Another Older Villager Mortality toggle (.vf2mort)."
        self.manifest["post_asset_patches"].append(second)
        with self.assertRaisesRegex(ValueError, "overlaps post-asset record"):
            self.verify()

    def test_swapped_runtime_flag_notes_and_variants_fail(self):
        mort = self._flag(self.manifest, "older_villager_mortality")
        preg = self._flag(self.manifest, "allow_older_pregnancies")
        for key in ("note", "variants"):
            mort[key], preg[key] = preg[key], mort[key]
        self.assertEqual(mort["variants"][0]["offset"], hex(PREG_RAW_POINTER))
        with self.assertRaisesRegex(ValueError, "matching its setting"):
            self.verify()

    def test_a_dropped_runtime_flag_record_fails_when_the_setting_has_assets(self):
        # Holiday Furniture and Mobile Furniture Behaviors ship asset records
        # too, so dropping only their toggle kept the setting "reachable" and
        # passed, against the published B196 archive as well, while ticking
        # it installed the files and never set the flag byte.
        self.manifest["asset_patches"].append(
            _record("Assets/Mortality.fmap", b"mortality asset", ["older_villager_mortality"], self.files)
        )
        self.verify()
        posts = self.manifest["post_asset_patches"]
        count = len(posts)
        self.manifest["post_asset_patches"] = [
            p for p in posts if "older_villager_mortality" not in p["requires"]
        ]
        self.assertEqual(len(self.manifest["post_asset_patches"]), count - 1)
        with self.assertRaisesRegex(ValueError, r"\['older_villager_mortality'\] have no post-asset toggle record"):
            self.verify()

    def test_an_unknown_runtime_flag_setting_fails(self):
        flag = self._flag(self.manifest, "older_villager_mortality")
        flag["requires"] = ["core_executable", "some_new_setting"]
        self.manifest["settings"] = [
            row for row in self.manifest["settings"] if row["id"] != "older_villager_mortality"
        ] + [{"id": "some_new_setting"}]
        with self.assertRaisesRegex(ValueError, "not a known runtime-flag setting"):
            self.verify()

    def test_an_event_toggle_may_also_require_the_event_fonts(self):
        # Since #611 the exporter adds Render Unicode with In-Game Fonts to every record of the event settings
        # (require_event_fonts), Pick an Event's and Custom Events' runtime-flag toggles included. The B212 candidate
        # build at 944f7e6 failed the release gate on "['core_executable', 'pick_an_event',
        # 'render_unicode_in_game_fonts'] is not a known runtime-flag setting".
        import export_offline_patch_bundle as exporter

        fonts = exporter.EVENT_FONTS_SETTING_ID
        for setting in ("pick_an_event", "custom_events"):
            with self.subTest(setting=setting):
                self.assertIn(setting, exporter.RUNTIME_FLAG_SECTION_BY_SETTING)
                records = [{"requires": ["core_executable", setting]}, {"requires": ["core_executable", fonts]}]
                exporter.require_event_fonts(records)
                self.assertEqual(sorted(records[0]["requires"]), sorted(["core_executable", setting, fonts]))
                self.assertEqual(verifier._toggled_setting(frozenset(records[0]["requires"])), [setting])

    def test_the_event_fonts_are_no_pass_for_any_other_toggle(self):
        import export_offline_patch_bundle as exporter

        self._flag(self.manifest, "older_villager_mortality")["requires"].append(exporter.EVENT_FONTS_SETTING_ID)
        self.manifest["settings"].append({"id": exporter.EVENT_FONTS_SETTING_ID})
        with self.assertRaisesRegex(ValueError, "not a known runtime-flag setting"):
            self.verify()
        for requires in ({"core_executable", "pick_an_event", "custom_events"},
                         {"core_executable", "pick_an_event", exporter.EVENT_FONTS_SETTING_ID, "custom_events"},
                         {"core_executable", "older_villager_mortality", exporter.EVENT_FONTS_SETTING_ID}):
            with self.subTest(requires=sorted(requires)):
                self.assertNotEqual(len(verifier._toggled_setting(frozenset(requires))), 1)

    def test_the_section_table_is_the_exporters_own(self):
        import export_offline_patch_bundle as exporter

        self.assertIs(
            verifier._runtime_flag_sections().__class__, dict
        )
        self.assertEqual(verifier._runtime_flag_sections(), exporter.RUNTIME_FLAG_SECTION_BY_SETTING)
        # And the exporter refuses to emit a section the table does not give.
        with self.assertRaisesRegex(ValueError, "disagrees with RUNTIME_FLAG_SECTION_BY_SETTING"):
            exporter.setting_runtime_flag_post_asset_patches(
                [],
                output_exe_name="x.exe",
                runtime_flag={"source_section": ".vf2preg"},
                section_name=".vf2preg",
                setting_id="older_villager_mortality",
                feature_label="Older Villager Mortality Curve",
            )

    def test_the_transparency_log_must_be_named(self):
        del self.manifest["export_summary"]["transparency_log"]
        with self.assertRaisesRegex(ValueError, "transparency_log"):
            self.verify()

    def test_the_newest_real_release_passes(self):
        archive = newest_release_zip()
        identities = newest_release_identities()
        if archive is None or identities is None or not identities.is_file():
            self.skipTest("no release ZIP or identities file present in outputs/")
        verifier.verify_archive(archive, identities)


class HdArtZipsBesideAReleaseWithNoAiIconsTests(unittest.TestCase):
    """The B213 in-place update's gate: a release with No AI Icons records AND HD art in zips of its own.

    verify_archive's No AI Icons loop once reused the name `path` for each record's file_path, and the HD art check
    after it was handed that string ("Images/cheat_....png") instead of the archive: the gate crashed with
    AttributeError: 'str' object has no attribute 'parent' on the first release whose manifest lists hd_art_downloads.
    The synthetic release here has both, with a small 4x art zip beside it (never the real art)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.files, self.manifest, _exe = _synthetic_bundle()
        assets = self.manifest["asset_patches"]
        for index in range(15):
            row = _record(f"Images/cheat_noai{index:02d}.png", b"PNG no AI %d" % index,
                          ["core_executable", "cheat_upgrades", "no_ai_icons"], self.files)
            restore = f"payload/Original/cheat_noai{index:02d}.png"
            self.files[restore] = b"PNG stock icon %d" % index
            row.update(restore_source_path=restore, restore_source_sha256=_sha(self.files[restore]),
                       restore_source_size=len(self.files[restore]),
                       restore_requires=["core_executable", "cheat_upgrades"])
            assets.append(row)
        self.manifest["settings"].append({"id": "no_ai_icons"})
        # The 4x art, moved out into a zip of its own beside the patcher zip (work/hd_art_zips.py's shape).
        png = b"\x89PNG 4x art"
        listing = json.dumps({"format": "vvfp-hd-art-listing", "version": 1, "game": "vf", "scale": 4,
                              "pictures": [{"source": "Images/a.png", "file": "a.png", "kind": "grid",
                                            "logical_w": 8, "logical_h": 8, "texture_w": 32, "texture_h": 32,
                                            "png_sha256": _sha(png)}]}).encode()
        members = {"hd_art/4x/listing.json": listing, "hd_art/4x/a.png": png}
        name = f"{SYNTH_ROOT}-HD-Art-vf2-4x.zip"
        art_zip = self.dir / name
        with zipfile.ZipFile(art_zip, "w") as zipped:
            for rel, data in members.items():
                zipped.writestr(rel, data)
        self.manifest["hd_art_downloads"] = [{
            "name": name, "scale": 4, "size": art_zip.stat().st_size, "sha256": _sha(art_zip.read_bytes()),
            "files": {rel: {"size": len(data), "sha256": _sha(data)} for rel, data in members.items()},
        }]

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_hd_art_check_reads_the_archive_and_the_zip_beside_it(self):
        self.assertEqual(sum("no_ai_icons" in r["requires"] for r in self.manifest["asset_patches"]), 15)
        summary = verifier.verify_archive(_write_bundle(self.dir, self.files, self.manifest))
        self.assertEqual(summary["executable_variants"], len(verifier.EXECUTABLE_VARIANT_REQUIREMENTS))

    def test_a_missing_hd_art_zip_is_still_refused(self):
        (self.dir / self.manifest["hd_art_downloads"][0]["name"]).unlink()
        with self.assertRaisesRegex(ValueError, "missing beside"):
            verifier.verify_archive(_write_bundle(self.dir, self.files, self.manifest))


if __name__ == "__main__":
    unittest.main()
