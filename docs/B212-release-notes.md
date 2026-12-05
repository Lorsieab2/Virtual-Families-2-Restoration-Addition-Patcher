# VF2 B212 (PREVIEW) release notes

**This is a PREVIEW.** B212 has not yet been checked in a running game. Everything below is proven by the build and the tests only. Please try it on a copy of your families, and report anything that looks wrong.

**The patcher bundle.** The 32 executables are built from `main` at `daeb59a` (PR #609), seeded from the B211 matrix, in 8 parallel parts. The companion DLLs are built and the bundle is exported from `daeb59a` with the translation limits made again from the new executables (in the notes pull request). B212 is a new version, not an in-place update of B211. It carries everything B211 had, plus the changes below.

All 32 executables are rebuilt. They gain:
- the Difficulty Sliders' eleventh number (Collectible Frequency);
- health 0 in Story / Cheat Upgrades;
- the Owned Upgrades window's host;
- Pick an Event and Content Filters building the game's event list first;
- the Set Age to 18 question;
- the More Events 2 money query.

**B212 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B212`, because Virtual Families 2 names its save folder after the executable. See "Keeping your B211 families" below.

## New

- **Scrollable Item Slots (like the Decorate tab)** (#594). This is a new row, on by default and ticked by Owner's Defaults. It needs Fix Vanilla Game Bugs.
  - The tool tray keeps its 2 tools. Its 7 item places become a window onto a list of **512** places, the same size as the Decorate tab's storage.
  - To scroll it, drag from an empty place or turn the mouse wheel over the tray.
  - The store's "Tray is full" only shows when all 512 places are used. A new item goes into the first free place, and the tray scrolls to show it.
  - Your save is not changed, so it still loads in the unpatched game, which shows the 7 items in view. The items out of sight are kept in a file beside the save.
- **Add the Red Ball** (#591). This is a new row, on by default and ticked by Owner's Defaults. It needs Fix Vanilla Game Bugs.
  - Virtual Families 1's red Ball ($10, never used up) is back as the first row of the Flea Market, with or without All 36 Flea Market goods.
  - The game still had all of the Ball's code and pictures; only the store row was missing.
- **Owned Upgrades...** (#586). This is a new button on the Story / Cheat Upgrades page.
  - It has 18 tick boxes: the 10 Home Renovations, Anti-spam Software, the Rockhound Certificate, the On Call Maid, the Gardening Service, the Brokerage Account, the Food Club, the Health Plan and the Lucky Rock.
  - A ticked box means the family owns that upgrade.
  - **Apply** lists every change and asks Yes or No first. No changes nothing.
  - Turning an upgrade on is free.
- **Check Saves & Logs...** and **Repair Saves & Logs...** on the Tools tab (#590), the same as in the Virtual Villagers and Virtual Families 1 patchers.
  - **Check** marks each of one family's files OK, WRONG, NOTE or UNCHECKED: the save and its previous save, the slot name, the Family History log, the Names and Last Names files, Up to 28 Children, outfit pictures, Revive, Skin Tones, Family Statistics and `ldwLog.txt`. It only reads.
  - **Repair** offers only safe fixes. It backs up first and refuses while the game is running.
  - **Check logs automatically** (on by default) checks each saved family after the game closes, and asks **Repair** or **Not now** only when something can be put right.
- **Full Names on the Details Screen** (#597, #599). This is a new row, on by default. It needs Fix Vanilla Game Bugs.
  - Opening a family member's Details screen no longer cuts a long name to 18 letters.
  - The name box is wider. A name that still doesn't fit shows its start followed by "...".
- **Backups: Details...** (#596). Restore Saves and Back Up Saves' results get a Details... view of each backup: names, family members, generation, money, food, game speed, dates and the patcher logs kept. It only reads.
- **Search patch names:** (#598). A box above the patch list shows only the patches whose names contain what you type.
  - Patch Selection Settings' search now works the same way: it matches the typed text as one piece, not the words in any order.
- **Game Mechanics: food needed** (#587). The Family members page shows the food the family needs over 8 and 24 hours of real time so that no meal is missed, counting everyone at home and every baby on the way, and compares it with the food in the house.
- **Story / Cheat Upgrades: health 0** (#584). Health can be set from 0 to 100. Setting it to 0 first asks Yes or No (No is the default), because the family member may die or the game may act unpredictably.
- **More Events 2** (#582, #603, #607). 27 more family moments, plus three events put together fresh each time: **The Family Trip** ($100 to $500, only places you can afford), **Milestone** and **Good News From School / Work**. More Events then has 70 events.
  - Lines that need an age now have one: nobody does or says what their age doesn't normally let them (#603).
  - An event needs what its words take for granted: a spouse, a child at home, a job or the money (#607).
- **Change Sex, Gender Presentation and Original Looks** (#592). A new "Looks" group on the Story / Cheat Upgrades page, with **Change sex...**, **Gender presentation: use the other sex's look** and **Reset to original**.
  - **Change Sex and Gender Presentation** is a new row, off by default. Owner's Defaults and Select All tick it.
  - **Original Looks** is a new row, on by default.

## Difficulty Sliders: eleven, and the presets are final

- **Event and Collectible Frequency are now two sliders** (#583):
  - **0.1-10x Event Frequency** sets how often Random Events come, e-mail and pop-up. Owner's Defaults sets it to **4x**.
  - **0.1-10x Collectible Frequency** sets how often collectibles appear. Owner's Defaults sets it to **1x**.
  - If you used the old combined slider, your number carries over to both.
- **The Easy / Normal / Hard numbers are approved** (#581). They are unchanged from B211, with both frequency sliders at 1x in all three.

## Skin Tones

Skin Tones now matches the Virtual Villagers patcher (#593, #595, #600, #601).

- **Eleven tones.** The game's own skin, **Default/Base Game**, is first on the scale, followed by Porcelain through Ebony.
- **Babies:** 95% get a tone close to their parents' average, and 5% get any of the eleven. Twins and triplets match.
- **People who arrive** get any of the eleven tones. With a Preferred skin tone set, 80% of them get that tone.
- **Chance of random skin tone** (1 to 100) is new in the Settings... window.
- **Porcelain** has soft pink shadows.
- **Ebony** no longer turns too light on its lit side (the owner chose "B: medium cap").
- **The masks** were fixed from the owner's descriptions of every outfit and head. Eyebrows, lips, eye color and eye whites keep their colors, clothes are never toned, and hands, arms, legs and feet are toned all the way.
- A **Birth** record names the baby's tone, and **Reset to birth tone** writes an "Appearance changed" record.
- Every tone change is free.
- The Skin Tones row starts with the red IMPORTANT line.
- Owner's Defaults turns Chance of random skin tone on at **50**: half the babies get a random tone and half take theirs from their parents, as in Virtual Families 1 (#601). Default Patches leaves it off.

## Changed

- **Every patch with a Settings... button** starts its description with a red, bold line: "IMPORTANT: Before patching, please check Settings beside this patch's name to ..." (#588).
- **The patch list has no length limit** (#589). The mouse wheel works anywhere on a row, and the keyboard scrolls the list once it has focus.
- **The Bank Interest Rate Settings window** no longer says the same thing twice (#580).
- **More Events: Fireflies** now counts as an insect event for the Content Filters (#581).
- **Family Tree** loads its pictures more reliably (#608).

## Fixed (from the live test of the Virtual Families 1 patcher)

- **Pick an Event** now offers the game's own events in a fresh session (#585). Before, the list was empty until the first Random Event had happened.
- **Content Filters** now always apply (#585). Before, they never applied when the session started before the game's event list existed.
- **Set Age to 18** (Details) now asks "Set {name}'s age to 18? This changes their age from {age} to 18." with Yes and No (#585).

## Defaults

**Off by default:**
- Cheat Upgrades; Free and Guaranteed Cheats; All 36 Flea Market goods; All outfits and hairstyles always for sale;
- the transparent invisible-furniture swap; Up to 28 Children; Use Unicode Font;
- Skin Tones; Sharp Full Screen Picture (4K Filter); Content Filters; Content Notes; More Events; Every Random Event Can Happen; Learning Skills Never Fails;
- the eleven Difficulty Sliders (at 1x and 10% they are the normal game);
- Change Sex and Gender Presentation.

**On by default:** everything else, including the new Scrollable Item Slots, Add the Red Ball, Full Names on the Details Screen and Original Looks. The bundle offers 77 settings: 51 on and 26 off.

**Owner's Defaults** ticks everything except Up to 28 Children, Use Unicode Font, Content Filters and Learning Skills Never Fails. It sets each Difficulty Slider to the owner's own number: Prices, Sickness and Food Eaten 2x; Salary 0.5x; Bank Interest Rate 1%; Event Frequency 4x; the rest 1x.

## Keeping your B211 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B211` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B212`. That includes the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders (the new Item Slots files live in Patcher Data).

## Not yet tried in a running game

Nothing in B212 has been checked in a running game yet. That is why it is a PREVIEW.

## Checks

- All 32 variants are built from `daeb59a`, with 32 distinct executables. The hashes are in `docs/b212-matrix-manifest.md` and the identities in `data/vf2/release-identities-B212.json`.
- The translation limits were made again from the new executables: Set Age to 18's Yes and No buttons (records 4114 and 4115) have 62 bytes of room, like Revive's and Pick an Event's buttons, and the game's own `"%s %i"` text has 132 bytes (was 140). The patch strings did not change, so #585's hand edit is what the generator makes.
- Every companion DLL (24, including the new `vf2slots_b200.dll`, `vf2ball_b200.dll`, `vf2details_b200.dll`, `vf2gender_b200.dll` and `vf2origlook_b200.dll`) is built fresh from `daeb59a` with the regenerated limits, and every one in the zip matches that build.
- The release gate passed: **RELEASE GATE PASSED**, the variant identities authenticated, no features lost against 32 retained releases (B179 to B211), and "shipped defaults match the SETTINGS table". The bundle reproduces the build on a clean install (8,194 of 8,194 files). The zip holds no "(TEST)" translation.
- Full test suite with release-only tests (12 workers): 4,574 passed, 172 skipped, 9,487 subtests passed; 6 files failed. Fixed in the notes pull request: two tests that pinned 0x1010 as the newest string record (now 0x1013, Set Age to 18). As for B211, the generated-source tests that need a build checkout (`test_generated_cpp_compiles`, `test_transparent_furniture_drop`, the spa lounger and hammock tests) pass in a build worktree at `daeb59a` (144 passed, 12 skipped; the drift guard in a worktree whose last build has Behavior Patches). `test_verify_offline_bundle_zip` read B211's zip, which lacks runners main now requires; against this zip it and the README counts tests pass (83 passed). The translation tests pass on the B212 matrix (114 passed).
- The pin tests that skip in the release run were run on their own: Change Sex / Original Looks (12 passed), Add the Red Ball on the B211 core and the 32 B212 executables (13 passed), and Family History's loader on the B212 core (4 passed with #610, a test-only fix).
- Every Python module of the unzipped bundle imports from the bundle itself (70 of 70).
- A default apply onto a clean copy of the game made `Virtual Families 2 - Modded B212.exe`, with all eleven Difficulty Slider words at the normal game and no Skin Tones, Sharp Picture, Story, Looks or Up to 28 Children DLL. An Owner's Defaults apply sets the owner's slider numbers (Event Frequency 4x and Collectible Frequency 1x in words 9 and 10), installs the Story, Skin Tones, Sharp Picture, Item Slots, Red Ball, Details, Change Sex and Original Looks DLLs, and writes "More Events.ini" (More Events, Content Notes and Every Random Event Can Happen on).
- Asset: `VF2-B212-Release.zip`, 174,558,403 bytes, SHA-256 `d6f9cb108c08ab8a9f87fa28e7b637e2f814969d226936ee5280cceee4dcc5bf`.
