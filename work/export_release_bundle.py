"""Export a release-ready offline patcher bundle from a finished matrix build.

Exists because a bundle that cannot produce a complete install looks
perfectly healthy until somebody actually installs it.

B169 shipped with 1263 asset patches where the build makes 6650 additions,
because `additive` used to export only the assets the manifest happened to
name. Installing it left the patched EXE indexing thousands of images that
were not in the folder: the family tree rendered with no background,
sprites drew in the wrong places and cursor art trailed across the screen.
Additive now means every asset the build adds to or changes in the base
game, and this script refuses to hand over a bundle that falls short.

`additive` is the right mode for a release: it carries every addition while
skipping files byte-identical to the clean payload, which the player already
has. `full` also works and additionally redistributes the untouched base
game, which makes the download far larger for no benefit.

Usage:
    python work/export_release_bundle.py --release B169 \
        --matrix-prefix VF2-B169-matrix-20260817
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_offline_patch_bundle as exporter  # noqa: E402  (needs ROOT/sys.path first)

def declared_variants() -> list[str]:
    """Variant names the matrix config declares, so none can be quietly skipped."""
    config = json.loads(
        (ROOT / "data" / "vf2" / "build-matrix-toggles.json").read_text(encoding="utf-8-sig")
    )
    return [v["name"] for v in config["variants"]]


def write_variant_identities(matrix_prefix: str, release: str) -> Path:
    """Emit the independent identity file for this release's variants."""
    sys.path.insert(0, str(ROOT / "work"))
    import export_release_variant_identities as identities

    records = identities.collect(matrix_prefix)
    payload = {
        "note": (
            "Compiled identity of every executable variant, read from the "
            "matrix build outputs rather than from the bundle that is being "
            "verified. Feed to verify_offline_bundle_zip.py --identities."
        ),
        "release": release,
        "matrix_prefix": matrix_prefix,
        "variants": records,
    }
    out = ROOT / "data" / "vf2" / f"release-identities-{release}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + chr(10), encoding="utf-8")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", required=True, help="Release name, e.g. B169")
    parser.add_argument("--matrix-prefix", required=True,
                        help="Matrix output prefix, e.g. VF2-B169-matrix-20260817")
    parser.add_argument("--out-dir", help="Bundle output directory")
    parser.add_argument("--asset-mode", default="additive", choices=["additive", "all", "full"],
                        help="additive (default) ships every addition; full also "
                             "redistributes the untouched base game")
    # The companion DLLs the dormant .vf2time / .vf2kids / .vf2hist / .vf2rfsh
    # loaders load. The exporter refuses a build that has a loader but no DLL,
    # so a release made without these flags failed outright (B201 needed a
    # hand edit here). Default: the release builds in runtime/build
    # (build_b200time.bat, build_b200kids.bat, build_b200history.bat,
    # build_b200refresh.bat). Each
    # setting keeps the behaviour the exporter's catalog gives it (Time
    # Controls a normal patch, Up to 28 Children and Family History log
    # Experimental, off by default); this script only supplies the files.
    parser.add_argument("--time-controls-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2time_b200.dll"),
                        help="Built vf2time_b200.dll shipped behind the time_controls setting")
    parser.add_argument("--up-to-28-children-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2kids_b200.dll"),
                        help="Built vf2kids_b200.dll shipped behind the up_to_28_children setting")
    parser.add_argument("--family-history-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2history_b200.dll"),
                        help="Built vf2history_b200.dll shipped behind the family_history setting")
    # HD Graphics' art, packed so that both scales fit inside the download (src/hd_art_pack.py build, build_hdart.bat).
    parser.add_argument("--hd-art-packs", default=str(ROOT / "runtime" / "build" / "hd_art"),
                        help="Folder of 2x.hdart, 4x.hdart, hdart_x64.dll and hdart_x86.dll")
    # Family Statistics: the Family History DLL loads it (build_b200stats.bat); no executable byte of its own.
    parser.add_argument("--family-statistics-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2stats_b200.dll"),
                        help="Built vf2stats_b200.dll shipped behind the family_statistics setting")
    # Random Events Scale With Money: the Family History DLL loads it (build_b200moneyevents.bat); no executable byte of
    # its own. Its pins are proven on the B200 and B209 core executables (runtime/b200_money_events_sites.py), so the
    # exporter accepts the DLL; still no default, so a release ships it only when --money-events-dll is given.
    parser.add_argument("--money-events-dll", default=None,
                        help="Built vf2moneyevents_b200.dll shipped behind the events_scale_with_money setting "
                             "(only once its pins are proved)")
    # Add the Red Ball: vf2outfits_b200.dll starts it (build_b200ball.bat); no executable byte of its own.
    parser.add_argument("--red-ball-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2ball_b200.dll"),
                        help="Built vf2ball_b200.dll shipped behind the red_ball setting")
    # Details Screen Upgrades: vf2outfits_b200.dll starts it (build_b200upgrades.bat); no executable byte of its own.
    parser.add_argument("--details-upgrades-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2upgrades_b200.dll"),
                        help="Built vf2upgrades_b200.dll shipped behind the details_upgrades setting")
    # Skin Tones: the .vf2skin loader loads it (build_b200skin.bat).
    parser.add_argument("--skin-tones-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2skin_b200.dll"),
                        help="Built vf2skin_b200.dll shipped behind the skin_tones setting")
    parser.add_argument("--store-refresh-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2refresh_b200.dll"),
                        help="Built vf2refresh_b200.dll shipped behind the r_refreshes_store setting")
    parser.add_argument("--last-names-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2lastnames_b200.dll"),
                        help="Built vf2lastnames_b200.dll (build_b200lastnames.bat) shipped behind the last_names setting")
    # Number Duplicate Names Automatically: the Last Names DLL loads it (build_b200numbers.bat); no executable byte.
    parser.add_argument("--number-names-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2numbers_b200.dll"),
                        help="Built vf2numbers_b200.dll shipped behind the number_names_automatically setting")
    parser.add_argument("--revive-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2revive_b200.dll"),
                        help="Built vf2revive_b200.dll (build_b200revive.bat) shipped behind the revive setting")
    # Custom Events: the .vf2cuev loader loads it (build_b200customevents.bat).
    parser.add_argument("--custom-events-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2customevents_b200.dll"),
                        help="Built vf2customevents_b200.dll (build_b200customevents.bat) shipped behind the "
                             "custom_events setting")
    # Story / Cheat Upgrades: an executable with Cheat Upgrades built loads it (build_b200story.bat).
    parser.add_argument("--story-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2story_b200.dll"),
                        help="Built vf2story_b200.dll (build_b200story.bat) shipped behind the cheat_upgrades setting")
    # Change Sex and Gender Presentation / Original Looks: vf2outfits_b200.dll (Fix Vanilla Game Bugs) starts them and
    # the Story / Cheat Upgrades DLL loads them too (no executable byte of their own; build_b200gender.bat,
    # build_b200origlook.bat).
    parser.add_argument("--gender-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2gender_b200.dll"),
                        help="Built vf2gender_b200.dll (build_b200gender.bat) shipped behind the "
                             "change_sex_and_gender setting")
    parser.add_argument("--original-looks-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2origlook_b200.dll"),
                        help="Built vf2origlook_b200.dll (build_b200origlook.bat) shipped behind the original_looks "
                             "setting")
    # Outfit Pictures has no byte of its own: its loader rides Fix Vanilla Game Bugs' .vf2bugs byte, and the
    # exporter ships the DLL behind that setting (build_b200outfits.bat).
    parser.add_argument("--outfit-pictures-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2outfits_b200.dll"),
                        help="Built vf2outfits_b200.dll shipped behind the fix_vanilla_game_bugs setting")
    # Fix Vanilla Game Bugs' two SDL fixes: vf2outfits_b200.dll starts them (build_b200winrestore.bat,
    # build_b200fsmouse.bat); no executable byte of their own.
    parser.add_argument("--window-restore-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2winrestore_b200.dll"),
                        help="Built vf2winrestore_b200.dll shipped behind the fix_vanilla_game_bugs setting")
    parser.add_argument("--fullscreen-mouse-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2fsmouse_b200.dll"),
                        help="Built vf2fsmouse_b200.dll shipped behind the fix_vanilla_game_bugs setting")
    # Full Names on the Details Screen: vf2outfits_b200.dll starts it too when it is there
    # (build_b200details.bat); no executable byte of its own.
    parser.add_argument("--details-names-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2details_b200.dll"),
                        help="Built vf2details_b200.dll shipped behind the full_names_on_details_screen setting")
    # Custom Stuff: Your Own Names: vf2outfits_b200.dll starts it too when it is there (build_b200custom.bat); no
    # executable byte of its own.
    parser.add_argument("--custom-names-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2custom_b200.dll"),
                        help="Built vf2custom_b200.dll shipped behind the custom_names setting")
    # Custom Stuff: Your Own Likes and Dislikes: the same (build_b200likes.bat).
    parser.add_argument("--custom-likes-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2likes_b200.dll"),
                        help="Built vf2likes_b200.dll shipped behind the custom_likes setting")
    # Fraternal Twins/Triplets: the same (build_b200twins.bat).
    parser.add_argument("--fraternal-twins-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2twins_b200.dll"),
                        help="Built vf2twins_b200.dll shipped behind the fraternal_twins setting")
    # Fix Vanilla Game Bugs' e-mail hint: vf2outfits_b200.dll starts it too (build_b200mailhint.bat); no executable
    # byte of its own.
    parser.add_argument("--mail-hint-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2mailhint_b200.dll"),
                        help="Built vf2mailhint_b200.dll shipped behind the fix_vanilla_game_bugs setting")
    # Sharp Full Screen Picture (AI 4K Filter): vf2outfits_b200.dll starts it when it is there (build_b200sharp.bat);
    # no executable byte of its own.
    parser.add_argument("--sharp-picture-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2sharp_b200.dll"),
                        help="Built vf2sharp_b200.dll shipped behind the sharp_picture setting")
    # Scrollable Item Slots (like the Decorate tab): vf2outfits_b200.dll starts it when it is there
    # (build_b200slots.bat); no executable byte of its own.
    parser.add_argument("--scrollable-slots-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2slots_b200.dll"),
                        help="Built vf2slots_b200.dll shipped behind the scrollable_item_slots setting")
    # Furniture Layering and Free Placement: vf2outfits_b200.dll starts each when it is there (build_b200layers.bat,
    # build_b200freeplace.bat); no executable byte of their own.
    parser.add_argument("--furniture-layering-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2layers_b200.dll"),
                        help="Built vf2layers_b200.dll shipped behind the furniture_layering setting")
    parser.add_argument("--free-placement-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2freeplace_b200.dll"),
                        help="Built vf2freeplace_b200.dll shipped behind the free_placement setting")
    # Unicode text: one DLL for both exclusive settings (the exporter ships it under two names) and the
    # patcher-made letters, made at export from work/vanilla_runtime_payload/Images (build_b200unicode.bat).
    parser.add_argument("--unicode-text-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2unicode_b200.dll"),
                        help="Built vf2unicode_b200.dll shipped behind render_unicode_in_game_fonts / use_unicode_font")
    # Copy and Paste in Text Boxes: the same source built as vf2clip_b200.dll (build_b200unicode.bat clip).
    parser.add_argument("--clip-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2clip_b200.dll"),
                        help="Built vf2clip_b200.dll shipped behind copy_paste_text_boxes")
    # Translations (build_b200tr.bat).
    parser.add_argument("--translations-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2tr_b200.dll"),
                        help="Built vf2tr_b200.dll shipped behind translations")
    # Keep the Game's Own Log (ldwLog.txt) (build_b200gamelog.bat).
    parser.add_argument("--game-log-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2gamelog_b200.dll"),
                        help="Built vf2gamelog_b200.dll shipped behind keep_game_log")
    # Custom Save Folder (build_save_folder.bat; the Virtual Villagers patcher's companion): shipped with every patch.
    parser.add_argument("--save-folder-companion",
                        default=str(ROOT / "runtime" / "build" / "VF2 Save Folder.dll"),
                        help="Built 'VF2 Save Folder.dll' shipped with every patch")
    # Title Screen Player Name Box (build_b200titlebox.bat).
    parser.add_argument("--title-box-dll",
                        default=str(ROOT / "runtime" / "build" / "vf2titlebox_b200.dll"),
                        help="Built vf2titlebox_b200.dll shipped behind title_screen_player_name_box")
    args = parser.parse_args()

    outputs = ROOT / "outputs"
    prefix = args.matrix_prefix + "-"
    exe = f"Virtual Families 2 - {args.release}.exe"
    # Resolved once, absolutely: the exporter runs with cwd=ROOT while
    # verify() runs in the caller's directory, so a relative --out-dir would
    # be exported to one place and verified in another.
    out_dir = (
        Path(args.out_dir).resolve()
        if args.out_dir
        # Named to match the archive stem: verify_offline_bundle_zip.py
        # requires the ZIP root to equal the archive name, so a
        # "-Release-Bundle" directory had to be renamed by hand before
        # packaging B173 and B174.
        else outputs / f"VF2-{args.release}-Release"
    )

    variants = sorted(
        d.name[len(prefix):] for d in outputs.glob(prefix + "*")
        if d.is_dir() and "logs" not in d.name
    )
    # Every variant the matrix declares must be present. Checking only
    # core/final_all_enabled would let a bundle ship whose image counts
    # verify fine off the all-enabled build, while
    # select_exact_executable_overlays() rejects the user-selectable setting
    # combination whose overlay never made it in.
    declared = declared_variants()
    absent = sorted(set(declared) - set(variants))
    if absent:
        detail = "\n  ".join(absent)
        print(f"matrix output incomplete: {len(absent)} of {len(declared)} declared "
              f"variants missing:\n  {detail}", file=sys.stderr)
        return 1

    exporter = ROOT / "work" / "export_offline_patch_bundle.py"
    help_text = subprocess.run([sys.executable, str(exporter), "--help"],
                               capture_output=True, text=True, cwd=ROOT).stdout
    flags = {t for t in help_text.replace("[", " ").replace("]", " ").split()
             if t.startswith("--")}

    def exe_for(name: str) -> str:
        return str(outputs / (prefix + name) / exe)

    argv = [
        "--build-dir", str(outputs / (prefix + "final_all_enabled")),
        "--out-dir", str(out_dir),
        "--patched-exe", exe_for("core"),
        "--final-playtest-native-exe", exe_for("final_all_enabled"),
        "--final-playtest-all-enabled",
        "--include-patcher-scripts",
        "--include-exe-replacement",
        # Declares this a player-facing release, so the exporter
        # refuses to package if any executable-overlay setting would
        # be silently dropped. B183 shipped 23 settings where B181
        # shipped 35 and every step reported success.
        "--release-bundle",
        "--asset-mode", args.asset_mode,
        "--mobile-sound-assets-dir",
        str(ROOT / "patcher_assets" / "optional_patches" / "mobile_sound_assets"),
        # The shipped identity manifest has PE structure metadata but no exact
        # SHA-256 for the vanilla EXE, so the EXE itself supplies the identity.
        "--vanilla-exe", str(ROOT / "work" / "vanilla_runtime_payload" / "Virtual Families 2.exe"),
        "--name", args.release,
        "--force",
    ]
    # Always passed; a missing file is left to the exporter, which names it
    # ("pass --time-controls-dll ...") rather than ship a setting that does
    # nothing.
    for flag, value in (("--time-controls-dll", args.time_controls_dll),
                        ("--up-to-28-children-dll", args.up_to_28_children_dll),
                        ("--family-history-dll", args.family_history_dll),
                        ("--family-statistics-dll", args.family_statistics_dll),
                        ("--skin-tones-dll", args.skin_tones_dll),
                        ("--store-refresh-dll", args.store_refresh_dll),
                        ("--revive-dll", args.revive_dll),
                        ("--custom-events-dll", args.custom_events_dll),
                        ("--story-dll", args.story_dll),
                        ("--gender-dll", args.gender_dll),
                        ("--original-looks-dll", args.original_looks_dll),
                        ("--last-names-dll", args.last_names_dll),
                        ("--number-names-dll", args.number_names_dll),
                        ("--outfit-pictures-dll", args.outfit_pictures_dll),
                        ("--window-restore-dll", args.window_restore_dll),
                        ("--fullscreen-mouse-dll", args.fullscreen_mouse_dll),
                        ("--details-names-dll", args.details_names_dll),
                        ("--custom-names-dll", args.custom_names_dll),
                        ("--custom-likes-dll", args.custom_likes_dll),
                        ("--fraternal-twins-dll", args.fraternal_twins_dll),
                        ("--mail-hint-dll", args.mail_hint_dll),
                        ("--red-ball-dll", args.red_ball_dll),
                        ("--details-upgrades-dll", args.details_upgrades_dll),
                        ("--sharp-picture-dll", args.sharp_picture_dll),
                        ("--scrollable-slots-dll", args.scrollable_slots_dll),
                        ("--furniture-layering-dll", args.furniture_layering_dll),
                        ("--free-placement-dll", args.free_placement_dll),
                        ("--unicode-text-dll", args.unicode_text_dll),
                        ("--clip-dll", args.clip_dll),
                        ("--title-box-dll", args.title_box_dll),
                        ("--game-log-dll", args.game_log_dll),
                        ("--save-folder-companion", args.save_folder_companion),
                        ("--translations-dll", args.translations_dll)):
        if flag not in flags:
            print(f"exporter has no {flag}; the companion DLL would be absent", file=sys.stderr)
            return 1
        argv += [flag, str(Path(value).resolve())]
    argv += ["--hd-art-packs", str(Path(args.hd_art_packs).resolve())]
    if args.money_events_dll:              # passed only when given (no default yet)
        argv += ["--money-events-dll", str(Path(args.money_events_dll).resolve())]
    unwired = []
    for v in variants:
        if v in ("core", "final_all_enabled"):
            continue
        flag = "--" + v.replace("_", "-") + "-exe"
        if flag in flags:
            argv += [flag, exe_for(v)]
        else:
            unwired.append(v)
    if unwired:
        detail = "\n  ".join(unwired)
        print(f"exporter has no flag for {len(unwired)} built variant(s); their "
              f"overlays would be silently absent:\n  {detail}", file=sys.stderr)
        return 1

    missing = [a for a in argv if a.endswith(".exe") and not Path(a).is_file()]
    if missing:
        detail = "\n  ".join(missing)
        print(f"missing exe inputs:\n  {detail}", file=sys.stderr)
        return 1

    print(f"exporting {args.release} from {len(variants)} variants, "
          f"asset-mode={args.asset_mode}")
    result = subprocess.run([sys.executable, str(exporter)] + argv, cwd=ROOT)
    if result.returncode != 0:
        return result.returncode

    return verify(
        out_dir,
        outputs / (prefix + 'final_all_enabled'),
        args.matrix_prefix,
        args.release,
    )


def verify(out_dir: Path, build_dir: Path, matrix_prefix: str, release: str) -> int:
    """Refuse a bundle that cannot reproduce the build on a clean install.

    Count thresholds alone are not enough and have already let two broken
    releases through. The first shipped 1263 asset patches and installed a
    game missing 5700 images. The second shipped 6963 -- comfortably past
    any count floor -- while only 121 of its 646 Assets additions came
    along, so the fixtures and collision data were missing instead.

    So this simulates the install rather than trusting totals: clean base
    game plus everything the manifest writes must cover every Images and
    Assets file the build produced. Anything the build has and the install
    would not is listed by name.
    """
    # A release keeps manifest.json in the patcher files folder, not at the top.
    manifest = json.loads(
        (out_dir / exporter.PATCHER_FILES_FOLDER / "manifest.json").read_text(encoding="utf-8-sig")
    )
    summary = manifest["export_summary"]

    clean_index = json.loads(
        (ROOT / "data" / "vf2" / "clean-base-game-assets.json").read_text(encoding="utf-8-sig")
    )["files"]

    # Coverage is decided by CONTENT, not by path. Matching on paths alone
    # would call a stock file "covered" by the clean install even when the
    # build modified it and the bundle omitted the patch -- the installed
    # game would silently keep the vanilla bytes and this gate would report
    # success, which is exactly the kind of miss it exists to prevent.
    supplied: dict[str, set[str]] = {}
    # Invisible Furniture installs in two deliberate stages: the VISIBLE
    # graphic ships first so the item can be placed at all, and the fully
    # transparent version is an opt-in swap behind a second setting. Those
    # paths therefore differ from the build on purpose until the player
    # enables the swap, and the bundle does carry a patch for each.
    staged: set[str] = set()
    for patch in manifest.get("asset_patches", []):
        target = (patch.get("output_file_path") or patch.get("file_path") or "")
        target = target.replace("\\", "/")
        if not target.startswith(("Images/", "Assets/")):
            continue
        digest = patch.get("source_sha256")
        if digest:
            supplied.setdefault(target, set()).add(digest)
        if "invisible_furniture_visible_graphics" in (patch.get("requires") or ()):
            staged.add(target)

    produced_files = [
        p
        for root in ("Images", "Assets")
        for p in (build_dir / root).rglob("*")
        if p.is_file()
        and not exporter.is_non_runtime_source_path(p.relative_to(build_dir))
    ]
    produced = {p.relative_to(build_dir).as_posix() for p in produced_files}

    missing = []
    for path in produced_files:
        rel = path.relative_to(build_dir).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in supplied.get(rel, ()):
            continue                      # the bundle writes these exact bytes
        entry = clean_index.get(rel)
        if entry is not None and entry["sha256"] == digest:
            continue                      # already present, unmodified
        if rel in staged:
            continue                      # visible-first Invisible Furniture stage
        missing.append(rel)
    missing.sort()

    by_root = {}
    for rel in missing:
        by_root[rel.split("/")[0]] = by_root.get(rel.split("/")[0], 0) + 1

    print(f"\nverify: asset_mode={summary['asset_mode']} "
          f"asset_patches={summary['asset_patch_count']}")
    print(f"        build produces {len(produced)} Images/Assets files; "
          f"a clean install + this bundle reproduces {len(produced) - len(missing)} "
          "of them byte-for-byte")

    if missing:
        print("BUNDLE REJECTED: the install would be missing files the build "
              f"produced ({by_root}):", file=sys.stderr)
        for rel in missing[:20]:
            print("  - " + rel, file=sys.stderr)
        if len(missing) > 20:
            print(f"  ... and {len(missing) - 20} more", file=sys.stderr)
        return 1

    # Record what each feature combination actually compiled to, read from the
    # matrix outputs rather than from the bundle. verify_offline_bundle_zip.py
    # cannot authenticate the executables from manifest.json alone: this
    # exporter writes both the payload and the hashes describing it, so one
    # checked against the other only proves the bundle agrees with itself.
    # Emitting it here means every release has an independent identity source
    # without anyone having to remember a separate command.
    identities_path = write_variant_identities(matrix_prefix, release)
    print(f"recorded independent variant identities -> {identities_path}")

    print("bundle reproduces the build on a clean install")
    print(
        "gate the packaged ZIP with:" + chr(10) +
        f"  python work/verify_offline_bundle_zip.py <zip> "
        f"--identities {identities_path} --require-identities"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
