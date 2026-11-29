# VF2 B210 release notes

**The patcher bundle.** The 32 executables are built from `main` at `669aa6b` (PR #546; the release config was merged after it as #547), seeded from the B209 matrix, in 4 parallel parts. The companion DLLs are built and the bundle is exported from `5a762c5`. B210 is a new version, not an in-place update of B209. It carries everything B209 had, plus the changes below.

All 32 executables are rebuilt: each gains the Revive setting byte and the Revive row of the Special Upgrades store. (They also hold a sleeping Skin Tones switch, which stays off: Skin Tones comes in the next release.)

**B210 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B210`, because Virtual Families 2 names its save folder after the executable. See "Keeping your B209 families" below.

## New

- **Revive a Family Member** (#532, #533, #539, #543, #546; on by default). A new row in the Special Upgrades store brings back a family member of the current generation who died.
  - It costs $25,000 (free with Free and Guaranteed Cheats). The game's own box shows each person who can come back, with "Revive" and "Next"; choosing nobody gives the money back.
  - Someone who died younger than 20 comes back at the age they died; someone who died at 20 or older (or at an unknown age) comes back at 20 with their career, level and salary. They come back as the same person: name (long names too), looks, likes and dislikes and wish for children. Moods and needs start fresh.
  - A child or parent gets their own place in the Family Tree back. A spouse whose partner has since remarried comes back as a family member, drawn under the current spouse on the Family Tree.
  - A revived grown-up with no career stays at home and can still have babies.
  - Tools > **Revive Records...** records the people who died before this version from your saves, backups and logs, so they can be revived too. Every detail it could not find is marked.
- **Copy Player Slot: Move and Delete** (#528). Move carries a family and everything that belongs to it to another slot, after a backup; a family already in that slot is set aside, never deleted, and anything that goes wrong is put back. Delete sends every file of a slot (not your pictures) to the Recycle Bin, after asking twice.
- **Game Mechanics: Family members** (#530, #534, #536). Pick a family at the top of the window to see every person as their save holds them: age, health and sickness, the Details bars and the hidden needs, food groups, career and pay, likes and dislikes, wish for children, spouse, parents, children and a pregnancy.

## Fixed

- **Family History logs** (#529, #531, #534, #536):
  - "Earlier spouse" and "Remarried" were sometimes written about the wrong person.
  - A Start Over or eviction could leak into another slot's log.
  - A Start Over record now survives the game being closed before the next family.
  - Children 7 to 28 and grandparents get their family role.
  - A revived person who dies again is logged again.
  - Revive records use the whole name.
- **The Bathroom 2 notice and the Family Tree click window** (#543). The patch's own game windows were built without the game's own clean-up step, so pressing a button in them could close the game (this is what broke Buy on the Revive row in testing; B209's Bathroom 2 notice has the same fault). B210 fixes all of them.
- **Move Player Slot** refuses up front when a file it must change is read-only (#534).
- The (TEST) French translation file had three broken characters in the new Revive lines (#540; the file is not shipped).
- Game Mechanics shows pay with two decimals (#536).

## Defaults

**Off by default:** Cheat Upgrades; Free and Guaranteed Cheats; All 36 Flea Market goods; All outfits and hairstyles always for sale; the transparent invisible-furniture swap; Up to 28 Children; Use Unicode Font.

**On by default:** everything else, including the new Revive.

## Keeping your B209 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B209` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B210`. That includes both the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders.

## Tried in a running game

In a copy of the game patched with Owner's Defaults, on a test family:

- The Revive row shows its own icon in the Special Upgrades store, and Buy opens the picker.
- The picker's green button on the left is "Revive" and the red one is "Next". "Next" moved on without reviving anyone; "Revive" brought back a child who died at 4 ("Snap has come back to the family!"), who is back in the Family Tree with the other children.
- A late spouse with a career came back at 20 with that career, drawn under the current spouse in the Family Tree; the Family History says how they arrived ("Revived"); the family still loads after closing and reopening the game.
- The game closed normally afterwards.

## Checks

- All 32 variants are built from `669aa6b`, with 32 distinct executables. The hashes are in `docs/b210-matrix-manifest.md` and the identities in `data/vf2/release-identities-B210.json`.
- Skin Tones is held for the next release, while its GIMP files are hand-edited: B210's patcher has no Skin Tones row, window, pictures or DLL.
- Every companion DLL is built fresh from `5a762c5`, and every one in the zip matches that build.
- The string ids the Revive row adds (up to 4099) were proven to fit the game's own string index in all 32 executables (#540).
- The release gate passed: **RELEASE GATE PASSED**. The bundle reproduces the build on a clean install. The zip holds no "(TEST)" translation.
- Full test suite with release-only tests (2 workers): 3,143 passed, 919 skipped, 10,273 subtests passed. The only failures are the two generated-source tests that need a build checkout (`work/test_generated_cpp_compiles.py`, `work/test_transparent_furniture_drop.py`); they pass in a build worktree at the same commit (27 passed, 5 skipped), as for B209.
- Every Python module of the unzipped bundle imports from the bundle itself (57 of 57).
- A default apply turns off exactly the seven settings above; Owner's Defaults turns off only Up to 28 Children and Use Unicode Font.
- Asset: `VF2-B210-Release.zip`, 172,043,398 bytes, SHA-256 `4211201ddbf78fd182a42895a30577a3749abd89b9fbea55f5d0d8b2329b272a`.
