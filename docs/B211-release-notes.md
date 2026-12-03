# VF2 B211 (PREVIEW) release notes

**This is a PREVIEW.** B211 has not yet been checked in a running game. Everything below is proven by the build and the tests only. Please try it on a copy of your families, and report anything that looks wrong.

**The patcher bundle.** The 32 executables are built from `main` at `eed4df4` (PR #576), seeded from the B210 matrix, in 4 parallel parts. The companion DLLs are built and the bundle is exported from `313f9e1` (PR #577, which changes only the Skin Tones masks and their rules: no executable byte). B211 is a new version, not an in-place update of B210. It carries everything B210 had, plus the changes below.

All 32 executables are rebuilt. They gain the Difficulty Sliders' numbers, the Pick an Event, Custom Events and Story / Cheat Upgrades rows of the Special Upgrades store, the More Events hooks, the Last Names and Skin Tones switches, and the full screen fixes.

**B211 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B211`, because Virtual Families 2 names its save folder after the executable. See "Keeping your B210 families" below.

## New

- **Skin Tones (PREVIEW)** (#562, #567, #568, #577). Ten skin tones, from Porcelain to Ebony, in the Virtual Villagers patcher's final look. Babies take a tone from their parents; Tools > Skin Tones... sets a person's tone and shows a preview. The masks that say where skin is were made again from the workbench, and the head masks follow the same automatic rules as Virtual Villagers. Off by default.
- **Difficulty Sliders** (#552, #554, #575). Ten new rows, each with its own Settings... window: nine numbers from 0.1x to 10x (1x is the normal game) and the bank's interest rate, 1% to 11%. Time Warp charges the store's price with the Prices slider. Game Mechanics shows all ten.
  - **Easy / Normal / Hard** buttons set all ten at once. **These numbers are a first proposal and may change:**

    | Slider | Easy | Normal | Hard |
    |---|---|---|---|
    | Prices | 0.5x | 1x | 2x |
    | Sickness Speed | 0.5x | 1x | 2x |
    | Food Eaten | 0.5x | 1x | 2x |
    | Career Progress Speed | 2x | 1x | 0.5x |
    | Salary Payouts | 2x | 1x | 0.5x |
    | Food Gained per Food Source | 2x | 1x | 0.5x |
    | Skill/Career Practice Success | 2x | 1x | 0.5x |
    | Bank Interest Rate | 11% | 10% (the game's own) | 5% |
    | Age Timer Speed | 1x | 1x | 1x |
    | Event and Collectible Frequency | 1x | 1x | 1x |

- **Learning Skills Never Fails** (#575, off by default). Every skill or career practice succeeds.
- **Last Names** (#553, #573). Babies take the family's last name, people who arrive take one from a list, and an adopted child takes the family's name. Tools has a Last Names window.
- **Long names** (#549). The Names file is only ever added to, as in the Virtual Villagers patcher.
- **Revive writes a "Revived" record** in the Family History (#575), and Move Player Slot writes a "Family Moved" record (#550).
- **Keep the Game's Own Log** (#555, on by default). The game's own `ldwLog.txt` is kept instead of being wiped at every start.
- **Pick an Event** (#556). A Special Upgrades row that lets you choose any Random Event to happen.
- **Family Statistics** (#557, on by default; needs the Family History Log). Every save writes a plain text statistics file for that family, beside the save.
- **Custom Events, Content Filters and Content Notes** (#563). Write your own Random Events in plain text files (the same files work in the Virtual Families 1 patcher). Content Filters and Content Notes let you leave out or mark events by topic.
- **More Events** (#576, off by default; needs Custom Events). Forty added Random Events (20 e-mails and 20 pop-ups) from the Virtual Families 1 patcher. A second row, **Every Random Event Can Happen** (off by default), lets the added events happen without their age limits and needs.
- **Story / Cheat Upgrades** (#572, needs Cheat Upgrades). A free Special Upgrades row opens the Virtual Families 1 patcher's story page: set an age, fill or empty the bars, and the like, each at the store's price.
- **Sharp Full Screen Picture** (#574, off by default). Full screen draws the game's picture sharply up to 3840x2160 (4K), with black bars or stretched (Settings...). The mouse follows the picture.
- **Picture Studio** (#560, #570). A My pictures tab puts your own picture in the game's picture slots; the Picture Maker gets the Virtual Families 1 choices (direction, body position, ghost, stock pictures) and skin tones.
- **Cheat Upgrades: Max food** sets food to the maximum whatever the Food Gained slider says (#558).
- **Help**: "?" guides for the 14 patch rows that have them in the Virtual Families 1 patcher (#571). The Tools tab uses the same names as the other patchers (#569).

## Fixed

- **Fix Vanilla Game Bugs** (#559, #561):
  - A new family is saved right after the Adopt button.
  - No frozen picture after alt-tab, and the mouse works in full screen.

## Defaults

**Off by default:** Cheat Upgrades; Free and Guaranteed Cheats; All 36 Flea Market goods; All outfits and hairstyles always for sale; the transparent invisible-furniture swap; Up to 28 Children; Use Unicode Font; and, new in B211, Skin Tones, Sharp Full Screen Picture (4K Filter), Content Filters, Content Notes, More Events, Every Random Event Can Happen, Learning Skills Never Fails and the ten Difficulty Sliders (at 1x and 10% they are the normal game).

**On by default:** everything else, including the new Last Names, Keep the Game's Own Log, Pick an Event, Family Statistics and Custom Events.

**Owner's Defaults** ticks everything except Up to 28 Children, Use Unicode Font, Content Filters and Learning Skills Never Fails, and sets each Difficulty Slider to the owner's own number (for example Prices 2x, Salary 0.5x, Bank Interest Rate 1%).

## Keeping your B210 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B210` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B211`. That includes both the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders.

## Not yet tried in a running game

Nothing in B211 has been checked in a running game yet. That is why it is a PREVIEW.

## Checks

- All 32 variants are built from `eed4df4`, with 32 distinct executables. The hashes are in `docs/b211-matrix-manifest.md` and the identities in `data/vf2/release-identities-B211.json`.
- The translation limits were made again from the new executables (one more line the game cuts at English length, and five changed rooms for the game's own formatted text, one of them smaller); the patch strings did not change.
- Every companion DLL (19, including the new `vf2story_b200.dll` and `vf2sharp_b200.dll`) is built fresh from `313f9e1`, and every one in the zip matches that build.
- The release gate passed: **RELEASE GATE PASSED**, the variant identities authenticated, no features lost against 31 retained releases (B179 to B210), and "shipped defaults match the SETTINGS table". The bundle reproduces the build on a clean install (8,194 of 8,194 files). The zip holds no "(TEST)" translation.
- The gate now knows five settings the patcher carries out in its own code, with no record of their own: Content Filters, Content Notes, More Events, Every Random Event Can Happen and Learning Skills Never Fails. Each is accepted only when the shipped patcher holds its handling and the setting it works through (Custom Events, or the Skill/Career Practice Success slider) has a record.
- Full test suite with release-only tests (6 workers): 4,327 passed, 160 skipped, 10,656 subtests passed; 12 files failed. Fixed in the notes pull request: three Family History mutation tests that More Events made match twice, the "(TEST)" French file (167 new lines), the Special Upgrades row count (the Story row), and the README's setting counts; each passes again. As for B210, the generated-source tests that need a build checkout (`test_generated_cpp_compiles`, `test_transparent_furniture_drop`, the spa lounger and hammock tests) pass in a build worktree at `eed4df4` (105 passed, 12 skipped). The two bundle tests pass against this zip.
- Every Python module of the unzipped bundle imports from the bundle itself (64 of 64).
- A default apply onto a clean game folder made `Virtual Families 2 - Modded B211.exe`, with every Difficulty Slider at the normal game and no Skin Tones, Sharp Picture, Story or Up to 28 Children DLL. An Owner's Defaults apply sets the owner's slider numbers, installs the Story, Skin Tones and Sharp Picture DLLs, and writes "More Events.ini" (More Events, Content Notes and Every Random Event Can Happen on).
- Asset: `VF2-B211-Release.zip`, 174,145,598 bytes, SHA-256 `88196c58e344eb8ba48b0c6c72c63a871d97f53852627231d9f971670610cada`.

