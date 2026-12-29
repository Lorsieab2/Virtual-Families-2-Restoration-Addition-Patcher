#!/usr/bin/env python3
"""The patched executables must not change save-folder handling.

THE OWNER'S INSTRUCTION, recorded verbatim because it names a consequence
rather than a preference:

    "MAKE SURE THE MODIFIED EXES DO NOT HARDCODE ANY SPECIFIC SAVE FOLDER
    NAMES. THAT FUNCTIONALITY SHOULD BE ENTIRELY IDENTICAL TO BASE-GAME
    BEHAVIOR. CHANGING ANY PART OF IT WILL CAUSE UNNECESSARY BUGS AND CRASHES
    AND IT ALREADY HAS IN THE PAST!"

So this is not a style rule. A save path that differs from the stock game
sends a player's saves somewhere the base game will not look, and the failure
shows up as lost progress rather than as a crash at the patch site.

WHAT THIS CHECKS, AND WHY IT IS A COMPARISON RATHER THAN A BLACKLIST.
Asserting "the patched exe contains no path strings" would be wrong: the
stock game legitimately contains one, and a patched build must keep it. The
property that matters is SAMENESS -- the patched image resolves saves from
exactly the path strings the stock image does, no more and no fewer. A
blacklist would fail on the stock string; a whitelist would pass a build that
dropped it. Comparing the two sets catches an addition AND a deletion.

THE BASELINE IS THE VANILLA EXE, NOT A RELEASE PAYLOAD.
work/vanilla_runtime_payload/Virtual Families 2.exe is the verified stock
game. The release payload's "Final All-Enabled Native" executable is NOT a
baseline: export_offline_patch_bundle.py copies the patched
final_playtest_native_exe into the payload under that label, so comparing
against it compares a build with a packaged copy of itself and would accept a
regression already present in the previous release.

The difference is measurable rather than theoretical. Against the true
vanilla image the marker "Last Day of Work" appears once (the copyright
string); in every patched build it appears three times, because the mod adds
the "Last Day of Work Poster" furniture item and its achievement text. A
check that compares patched against patched sees 3 == 3 and reports
agreement while telling you nothing about save paths.

WHY DECODED STRINGS RATHER THAN MARKER COUNTS.
Counting occurrences of marker byte sequences does not establish that the
path strings are unchanged, in either direction:

  * it counts things that are not paths -- "Last Day of Work Poster" is a
    store item, and the one "Documents" hit in the stock image is
    eString_ShreddingDocuments, an activity name;
  * it is blind to a substitution that preserves the count. Rewriting the
    save root from \\LDW to \\XYZ, or to Documents\\Other, can leave every
    marker count identical.

So this decodes complete ASCII and UTF-16LE strings from both images and
compares the path VALUES.

MEASURED: across all 160 built executables in outputs/ (B178 through B185),
every variant carries exactly the stock set, and the only save-path string
the game has is "\\LDW" -- which sits in the image beside "\\images\\",
"\\sounds\\", "\\assets\\" and the "%s%d.ldw" save-file format, i.e. the
save-path machinery itself.

VERIFIED AGAINST KNOWN-BADS. Each of these is detected: adding C:\\VF2Saves;
adding Documents\\LDW\\Virtual Families 2; swapping \\LDW for \\XYZ (the
count-preserving case above); and adding a UTF-16 "My Games\\VF2".

The generator is checked too, since a hardcoded path introduced there would
reach every variant at once.
"""
import ast
import os
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "work" / "patch_mobile_furniture_pack.py"
OUTPUTS = ROOT / "outputs"
VANILLA_EXE = ROOT / "work" / "vanilla_runtime_payload" / "Virtual Families 2.exe"

BACKSLASH = chr(92)

# Names that would indicate save-location handling. Deliberately broad: a
# false positive costs one investigation, a false negative costs saves.
SAVE_PATH_MARKERS = (
    "My Games",
    "SavedGames",
    "Saved Games",
    "Last Day of Work",
    "Documents",
    "AppData",
    "LOCALAPPDATA",
    "APPDATA",
    "USERPROFILE",
    "LDW",
    "ldw",
)

# A drive-absolute or UNC path is a hardcoded location whatever it is named,
# so it counts even without a marker -- "C:\VF2Saves" contains none of the
# names above. The trailing run is required because compiled code is full of
# byte pairs that decode as "\\Q" or "X:\", which are opcodes and not paths.
ABSOLUTE_PATH = re.compile(
    r"^(?:[A-Za-z]:[" + re.escape(BACKSLASH) + r"/]"
    r"|" + re.escape(BACKSLASH * 2) + r"[A-Za-z0-9_.-]{2,})"
    r"[A-Za-z0-9_. -]{2,}[" + re.escape(BACKSLASH) + r"/]?")

# Asset references are relative resource names, not save locations. The mod
# legitimately adds several (the LDW poster art is "Furniture/LDWPoster1Std.png",
# which carries the studio name without going near a save folder).
ASSET_PREFIXES = ("Furniture/", "Images/", "Assets/", "Sounds/")
ASSET_SUFFIXES = (".png", ".jpg", ".bmp", ".swf", ".wav", ".ogg", ".mp3")


def _decoded_strings(data, minlen=3):
    """Every printable ASCII and UTF-16LE string in an image."""
    found = []
    for match in re.finditer(rb"[\x20-\x7e]{%d,300}" % minlen, data):
        found.append(match.group().decode("ascii"))
    for match in re.finditer(rb"(?:[\x20-\x7e]\x00){%d,300}" % minlen, data):
        found.append(match.group().decode("utf-16-le"))
    return found


def save_path_strings(data):
    """The complete path strings in an image that could locate a save folder."""
    found = set()
    for text in _decoded_strings(data):
        named = (any(marker in text for marker in SAVE_PATH_MARKERS)
                 and (BACKSLASH in text or "/" in text or text.endswith(":")))
        if not (named or ABSOLUTE_PATH.match(text)):
            continue
        if any(prefix in text for prefix in ASSET_PREFIXES):
            continue
        if text.lower().endswith(ASSET_SUFFIXES):
            continue
        found.add(text)
    return found


def _newest_matrix_exe(pattern):
    """The newest matrix build's exe matching a variant name fragment."""
    if not OUTPUTS.is_dir():
        return None
    candidates = sorted(
        (p for p in OUTPUTS.glob("VF2-B*-matrix-*%s/*.exe" % pattern)),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else None


# Keys of the patch manifest's dicts (manifest["..."] = {...} only: other dicts' descriptions, such as the store
# rows', do reach the game) whose values are prose for patch-manifest.json, never code or image data.
# The Custom Save Folder entry's "redirects" text names the Documents lookups it covers ("every Documents lookup
# of the process (shell32's SHGetSpecialFolderPathA/W, ..."): "Documents" plus the "/" of "A/W" made it look like
# a path. Only such a value itself is left out; a literal anywhere else is still checked.
MANIFEST_PROSE_KEYS = ("redirects", "description")


def _without_manifest_prose(source):
    """The source with every MANIFEST_PROSE_KEYS value of a manifest["..."] = {...} dict blanked out."""
    lines = [line.encode("utf-8") for line in source.split("\n")]      # ast columns count UTF-8 bytes
    for statement in ast.walk(ast.parse(source)):
        if not (isinstance(statement, ast.Assign)
                and any(isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name)
                        and target.value.id == "manifest" for target in statement.targets)):
            continue
        for node in ast.walk(statement.value):
            if not isinstance(node, ast.Dict):
                continue
            for key, value in zip(node.keys, node.values):
                if not (isinstance(key, ast.Constant) and key.value in MANIFEST_PROSE_KEYS
                        and isinstance(value, (ast.Constant, ast.JoinedStr))):
                    continue
                for number in range(value.lineno - 1, value.end_lineno):
                    line = lines[number]
                    start = value.col_offset if number == value.lineno - 1 else 0
                    end = value.end_col_offset if number == value.end_lineno - 1 else len(line)
                    lines[number] = line[:start] + b" " * (end - start) + line[end:]
    return "\n".join(line.decode("utf-8") for line in lines)


class TheGeneratorAddsNoSavePath(unittest.TestCase):
    def test_manifest_prose_is_left_out_but_a_literal_in_code_is_not(self):
        """Known-bad and known-good input for the narrowing below."""
        path = "Documents" + BACKSLASH * 2 + "LDW" + BACKSLASH * 2 + "Virtual Families 2"
        source = (
            "manifest['SaveFolder'] = {\n"
            '    "redirects": (\n'
            '        "every Documents lookup of the process (shell32\'s SHGetFolderPathA/W, "\n'
            '        "in memory"\n'
            "    ),\n"
            '    "description": "saves stay in Documents/LDW as always",\n'
            '    "path": "' + path + '",\n'
            "}\n"
            "cpp = '    static const char kSave[] = \"" + path + BACKSLASH * 2 + "Saves\";'\n"
        )
        self.assertNotIn("every Documents lookup", _without_manifest_prose(source))
        self.assertNotIn("in memory", _without_manifest_prose(source))
        self.assertNotIn("as always", _without_manifest_prose(source))
        offenders = _save_path_literals(source)
        # the path in generated code and the path under a non-prose key are both still caught; the prose is not
        self.assertEqual(len(offenders), 2, offenders)
        self.assertIn(path, offenders)                                   # the "path" key's value
        self.assertIn(path + BACKSLASH * 2 + "Saves", offenders)         # the literal in generated C++
        # a neighbour on the prose value's own line is still checked
        forward = "Documents/LDW/Virtual Families 2"
        self.assertEqual(_save_path_literals(
            'manifest["A"] = {"description": "saves stay in Documents/LDW", "path": "%s"}' % forward), [forward])
        # and so is a description outside the manifest: the store rows' descriptions are the game's own text
        self.assertEqual(_save_path_literals('CHEAT_UPGRADE_ITEMS = [{"description": "%s"}]' % forward), [forward])
        # the narrowing must not blind the check: a real constant still counts
        self.assertTrue(_looks_like_a_path(
            "Documents" + BACKSLASH + "LDW" + BACKSLASH + "Virtual Families 2"))
        self.assertFalse(_looks_like_a_path(
            "Documents" + BACKSLASH + "LDW" + BACKSLASH + "<executable name>"
            + BACKSLASH + "ldwLog.txt"))

    def test_no_save_folder_literal_is_written_into_the_patch(self):
        """A path literal in the generator would reach every variant.

        Comments are stripped: this file and the ledger discuss these names
        at length, and a substring search over raw source would match the
        prose explaining the rule rather than any emitted string.
        """
        source = GENERATOR.read_text(encoding="utf-8", errors="replace")
        offenders = _save_path_literals(source)
        self.assertEqual(
            offenders, [],
            "the generator emits a save-path literal, which would change save "
            "handling in every variant: %s" % offenders[:4])


def _looks_like_a_path(lit):
    # A marker alone is not a path. "Last Day of Work Poster" is a store
    # item and "You bought a Last Day of Work poster." is its message --
    # both contain the studio name and neither goes near a save folder.
    # Requiring a path SEPARATOR alongside the marker is what separates a
    # location from a product name. Without this the check fires on two
    # shop strings and would have been silenced rather than narrowed,
    # which is how a guard ends up asserting nothing.
    # Scoped to marker-plus-separator rather than reusing the image
    # scan's absolute-path rule: this is Python source, not the emitted
    # image, and it legitimately contains build-HOST paths that never
    # reach the player -- "C:/Users/Owner" appears inside the guard that
    # rejects a leaked build path, and r"C:\Windows" is the WinSxS
    # lookup default. Flagging those would be flagging the check itself.
    # A "<placeholder>" in angle brackets is prose describing a path, not
    # a path: "<" and ">" are not allowed in a Windows file name, so no
    # usable path constant can hold one. Keep the Game's Own Log's (#555)
    # manifest entry "Documents\LDW\<executable name>\ldwLog.txt, rolled
    # to ..." is such a description; it goes to patch-manifest.json, never
    # into the image (the image scan below still checks every executable).
    if re.search(r"<[^<>]+>", lit):
        return False
    if not any(marker in lit for marker in SAVE_PATH_MARKERS
               if marker not in ("LDW", "ldw")):
        return False
    return BACKSLASH in lit or "/" in lit or lit.endswith(":")


def _save_path_literals(source):
    """The string literals in generator source that look like a save path, sorted.

    Comment lines and the manifest's prose values (MANIFEST_PROSE_KEYS) are left out.
    """
    code = "\n".join(
        line for line in _without_manifest_prose(source).splitlines()
        if not line.lstrip().startswith("#")
    )
    # Only C string literals reach the patched image. Python-side names
    # like CCollectableItem::SaveState are engine symbols, not paths.
    literals = re.findall(r'"([^"\n]{4,120})"', code)
    return sorted(lit for lit in literals if _looks_like_a_path(lit))

class ThePatchedImageMatchesTheStockImage(unittest.TestCase):
    """Compare a patched build against the verified vanilla executable."""

    def setUp(self):
        # work/vanilla_runtime_payload is a build prerequisite -- build_matrix.ps1
        # refuses to run without it -- so its absence means this clone cannot
        # build either, and the check is skipped rather than failed. When a
        # matrix build IS present the comparison is mandatory: skipping it
        # then would be the "green suite over an unverified artifact" this
        # repository keeps producing.
        self.patched = _newest_matrix_exe("final_all_enabled")
        if self.patched is None:
            if os.environ.get("VF2_REQUIRE_SAVE_PATH_CHECK") == "1":
                self.fail(
                    "VF2_REQUIRE_SAVE_PATH_CHECK=1 but no matrix build is "
                    "present in outputs/ to compare against vanilla")
            self.skipTest(
                "no matrix build present to compare (set "
                "VF2_REQUIRE_SAVE_PATH_CHECK=1 to make this a failure, as a "
                "post-build release gate should)")
        if not VANILLA_EXE.is_file():
            self.skipTest(
                "work/vanilla_runtime_payload is not populated in this clone, "
                "so there is no verified stock image to compare against")

    def test_save_path_strings_are_unchanged(self):
        patched = save_path_strings(self.patched.read_bytes())
        stock = save_path_strings(VANILLA_EXE.read_bytes())

        added = sorted(patched - stock)
        self.assertEqual(
            added, [],
            "%s introduces save-path strings the stock game does not have, "
            "which would send saves where the base game will not look: %s"
            % (self.patched.name, added))

        dropped = sorted(stock - patched)
        self.assertEqual(
            dropped, [],
            "%s is missing save-path strings the stock game has, which would "
            "change where saves are read from: %s"
            % (self.patched.name, dropped))


if __name__ == "__main__":
    unittest.main()
