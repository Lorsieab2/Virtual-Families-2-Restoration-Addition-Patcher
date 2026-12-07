# VF2 B212 (PREVIEW) release notes

**This is a PREVIEW.** Everything below is proven by the build and the tests. **All of the live checks in a running game passed** (see "Checked in a running game"), but some of the newest changes have not been tried in a running game yet (see "Not yet tried in a running game"). Please try it on a copy of your families, and report anything that looks wrong.

**The patcher bundle.**
- The 32 executables are built from `main` at `129dda2` (PR #627), seeded from the B211 matrix, in 8 parallel parts.
- The companion DLLs are built, and the bundle is exported, from the same commit.
- The translation limits were made again from the new executables (in the notes pull request). B212 is a new version, not an in-place update of B211. It carries everything B211 had, plus the changes below.

All 32 executables are rebuilt. They gain:
- the Difficulty Sliders' eleventh number (Collectible Frequency);
- health 0 in Story / Cheat Upgrades;
- the Owned Upgrades window's host;
- Pick an Event and Content Filters building the game's event list first;
- the Set Age to 18 question;
- the More Events 2 money query;
- a Family History record for every cheat and value change made in the game (#625);
- exact pickups and All Children Collect Together (#627).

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
- **A face is now the same tone as the body** (#624). Before, a face could come out a little lighter than the neck, arms and legs (the owner saw it on Rosella Fischer's portrait), because the shading was worked out for a whole row of pictures at once, and some rows hold two people. Now each person is shaded once, from their own skin, for all of their pictures.
  - So a color is toned the same in every frame of a person, and nothing flickers or shimmers while they walk or turn.
  - Only the shading changed. The masks (where skin is) are the same.
- **Gray eye whites and gray irises stay untoned** (#622, merged f1c929c). This was a release blocker: on women 35 and 36 (`female_heads00` rows 35 and 36, front views), the gray eye whites and one gray iris were still toned, and the owner's rule is that eyes keep their own color.
  - The mask tool now finds a gray eye from the anatomy, not from color alone: a round pupil (at most 4 px each way), at least 3 hueless whites right beside it inside a white of at least 8 px, and a ring that is mostly darker than the lit face around it.
  - What stays untoned for such an eye: its gray iris, and every near-white or hueless gray pixel joined to it within 6 px. Every eye also keeps the hueless gray part of its white that is darker than the lit face (three-quarter views).
  - Toned eye-white pixels are 0 on every head sheet. The same gray-white sockets on other heads in both heads sets are untoned too. Pixels no longer toned: `female_heads00` 2,044, `female_heads10` 2,075, `male_heads00` 2,701, `male_heads10` 3,699, `bigheads00` 820, `bigheads10` 1,091.
  - These stay toned, each checked on real art: pale cheeks, the shine on the bridge of the nose, a cream scalp next to a mohawk, glints on glasses, hair strands over a forehead and a pale forehead jewel.
  - Every body sheet and the carrying sheet are unchanged.
  - A new test covers a wide gray-white eye with a gray iris and a pale cheek under it.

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

## Fixed

- **R Refreshes the Store** could stay off in one of the 32 executables (#620). The patcher looks for the store in the game's memory, and in that one build it found a few menu words that happened to look like the store. It now checks that what it found really is the store. The same check now also guards the title box and Render Unicode with In-Game Fonts, which use the same search.

## Fix Vanilla Game Bugs: the e-mail hint

- **"Drag {him/her} to the computer to read message!"** (#623). In the unpatched game, clicking the envelope at the top right while an e-mail waits showed this hint with its braces. With Fix Vanilla Game Bugs (on by default) it now names the person: "Drag her to the computer..." or "Drag him to the computer...", for the family member you had selected, or else the one at home. With several at home and none selected, it says "him/her" without the braces. A translation's own he/she words are filled the same way.
  - Virtual Families 1 had the same bug, fixed in its Fun Patcher (#165).
  - It is a small new DLL. The game file, your saves and the game's data are not changed.

## Island events in the game, and more (#610 to #617)

- **Island events show in the game itself, like Virtual Villagers** (#611). More Events (with its three mixers), Custom Events and Pick an Event no longer open a Windows window. They now use the game's own event popup, in the game's own fonts.
  - An e-mail event is a real e-mail: the envelope shows on the computer, and you see the event when you drop a family member on the computer to read it.
  - A popup event waits until the cheat menu or the store is closed, then shows in the game's popup.
  - These stay Windows windows, because the rule is for island events only:
    - cheat menus and Yes/No questions;
    - the Story / Cheat Upgrades messages;
    - the Time windows;
    - the Custom Events chooser list;
    - the patcher itself.
  - Each event has up to 4 answers. Long text is never cut: it wraps, and the page scrolls.
  - The three event patches now need **Render Unicode with In-Game Fonts**, for any letter the game's fonts lack. Ticking one of them ticks it, and Use Unicode Font cannot be on with them.
- **Every outcome lists what it did** (#615).
  - Under the result there is one line per effect, with the real number drawn (for example, the money gained or lost), as in Virtual Villagers.
  - An outcome that changes nothing says "(no effect)".
  - A line only shows when the effect reaches someone, and there is no line for a zero amount.
  - Every line can be translated.
- **Popups fit their text** (#617, from the #611 live check):
  - a long answer wraps inside a taller button, drawn with the game's own wide button picture;
  - the scroll arrows show only when the text is longer than its box;
  - "Pick This Event" fits inside its green button;
  - the text is white on popup events and the game's brown on e-mail events, as the game does it.
- **More Events: a replacement chance slider** (#614). More Events' row has a new **Settings...** button with a slider from 0% to 100%, in steps of 5. It sets how often a natural Random Event is replaced by one of the added events.
  - It is **30% in Default Patches** and **50% in Owner's Defaults**.
  - Before, each event drew a chance between 30% and 50%.
  - Events you pick yourself (Pick an Event, Roll the Dice, Custom Events) never use the chance.
- **Faster event loading** (#616).
  - The More Events list and the Custom Events fingerprints are now made once, instead of on every check.
  - The Custom Events chooser fills its list in one draw.
  - No freeze-sized cost was found in VF2, so these are small speed-ups.
- **Skin Tones: masks checked on every head and body** (#613, from the owner's "Check all the heads and bodies for the release"):
  - faces are toned up to the hairline, and eye whites, brows and lips are never toned (toned eye-white pixels went from 2,335 to 0);
  - tan, golden and blond hair beside the face is no longer toned on the women and men who have it;
  - woman 37's bare lower legs are toned, and the tulips on her skirt are not;
  - the Holiday pajamas' snowflakes are not toned, and the bare feet are toned whole;
  - small specks on hems and prints are no longer toned.
- The grayish eye whites on `female_heads00` rows 35 and 36 are fixed in this build (#622; see Skin Tones).
- Test-only and release-prep changes:
  - #610: the Family History loader test answers 0 for Check logs automatically.
  - #612: the first B212 notes, config, identities and counts.

## Logging: everything is written to the Family History log (#625, #626)

The owner's rule (2026-12-06, every Virtual Villagers and Virtual Families game) is "everything is important and must be logged". Both pull requests are merged. #626 is the companion DLLs and #625 is the executable and the patcher's tools. If the Family History DLL is missing, nothing is written and nothing else changes. If a family has no log, none is started, and a log that cannot be written is left as it is while the change stands.

**From the game (the executable, #625, merged 39e4835):**
- **Cheat Upgrades rows and the store's Special Upgrades** write one **Cheat** record each, with the row's English store name, the family member on the Details screen (if any) and the change as old to new. This covers money, food, owned or not owned, on or off, the bank interest rate, collected items, store prices (what $100.00 costs, with every price cheat and the Prices slider), the sock pile, the armed pregnancy one-shots, and each family member at home whose bar changed or who was cured.
  - Nothing is written when nothing changed, when Force Marriage Email has no one to propose, or when a row stops early (No on Set Age to 18, a full like list).
  - Divorce Spouse has no Cheat record, because its own Divorce record already covers it. The renovation styles are a look you pick, not a cheat, so they write nothing.
- **Set Age to 18** writes one **Values changed** record: age in whole years, health, happiness, energy and fed, before and after.
- **Owned Upgrades** writes one Cheat record per upgrade changed (for example "Food Club: not owned -> owned"). While the Brokerage Account is bought again and again until it counts as owned, the store rows stay quiet.

**From the patcher's tools (#625):**
- **Last Names window:** one **Renamed** record per person renamed. It is part of the same all-or-nothing change, so a failure undoes it too.
- **Repair Saves & Logs:** one **Repaired** record per repair done. "Give last names to everyone in the family tree" writes one Renamed record per person. The age of someone who died reads "(unknown)".
- **Game Speed:** one **Game speed changed** record (old speed, new speed, the backup's name, the generation), as in Virtual Families 1.
- **Restore Saves:** one **Backup restored** record in each restored slot's log (what was restored, where the saves were before, the generation). A backup you just restored still reads as "already matches".
- **Not logged on purpose:** Delete Slot (it wipes by design). Copy, Move, Rename Family and Skin Tones already wrote records.
- The Family History document (`docs/FAMILY_HISTORY.md`) describes the new records.

**From the companion DLLs (#626, merged 64b9f73):**
- **Cheat Upgrades' "Set exact values"** writes one **Values changed** record with the values as the list shows them, before and after. It lists only the fields that changed, and nothing when none did.
- **Custom Events and More Events** log who the event was about, the choice made and every effect line, with "(no effect)" when there was none. A Custom Event record gives each page's own choice. The spouse and child-of lookups fall back to the log.
- **Time Warp** writes a record once the warp is paid: the age added, the cost or free, and the family members.
- **Change Sex and Gender Presentation:** turning the presentation on or off writes an "Appearance changed" record, only when it actually changed.
- **Skin tone lines** are added to Marriage, Arrived and New Generation records, and the Revived record names the skin tone given back.
- **Last names:** each Birth, Arrived, New Generation or Marriage record gets a "Last name from:" line, and the Last Names tool reports where each name came from. The pool of used names now includes every last name in the log.
- **The family rules** (the baby's father, last names and "child of") also read the Conception and Birth records in the log. A birth after a load finds the father in the mother's last Conception record when the Family Tree no longer has his looks, and when the Family Tree lookup fails the birth father falls back to the conception father.
- The Family History DLL has new exports for all of this, and log readers for the other companions.

**Deliberate gaps (not logged yet):**
- **Outfits:** the game's outfit code knows only the picture, not the person wearing it. Logging it needs a new pinned site in the executable.
- **Careers:** there is no pinned address or calling convention for the career change in the docs. Logging it needs a new executable pin as well.
- **Revive candidates from logged deaths:** a Death record does not hold the villager bytes a revival restores.

## Pickups (#627)

The owner asked for these two patches in every Virtual Villagers and Virtual Families game.

- **Exact pickups.** This is a Fix Vanilla Game Bugs fix, on by default.
  - The bug: when a family member picks up a collectible, the game removed the nearest collectible of the same kind, up to 1,000 pixels away, not only the one they were dropped on. In Virtual Families 2 that could remove a second copy that the neighbor-collectible event had put on the ground.
  - Now a pickup only reaches as far as the drop itself (30 pixels), so only the item they were dropped on is taken. A single pickup is unchanged.
- **All Children Collect Together.** This is a new patch, **off by default and on in Owner's Defaults**.
  - Drop one child on a collectible in the yard, and at that moment every other child at home also gets the item, one copy each. A child is anyone under 14 whom the player could drag right now (at home, alive, not already in the hand).
  - The first copy goes into the Collection; any copy the family already has is sold for the game's own price, and the Collection goals count every copy. Once the others have the first copy, the dropped child's own pickup is a duplicate and is sold.
  - Then the children all run over and bend down for it, for show only: they already have the item, so it still counts if the walk is interrupted. Nothing is carried or taken from the yard. Each item is handed out only once, so dropping another child on the same item gives no more copies.
  - Messes and fossils that need the Rockhound Certificate are left out. Dropping a grown-up on an item is unchanged.
  - Each such drop writes one "Collected Together" record to the Family History log, naming the item and who got it.

## Defaults

**Off by default:**
- Cheat Upgrades; Free and Guaranteed Cheats; All 36 Flea Market goods; All outfits and hairstyles always for sale;
- the transparent invisible-furniture swap; Up to 28 Children; Use Unicode Font;
- Skin Tones; Sharp Full Screen Picture (4K Filter); Content Filters; Content Notes; More Events; Every Random Event Can Happen; Learning Skills Never Fails;
- the eleven Difficulty Sliders (at 1x and 10% they are the normal game);
- Change Sex and Gender Presentation; All Children Collect Together.

**On by default:** everything else, including the new Scrollable Item Slots, Add the Red Ball, Full Names on the Details Screen and Original Looks. The bundle offers 78 settings: 51 on and 27 off. (To be confirmed against the final build.)

**Owner's Defaults** ticks everything except Up to 28 Children, Use Unicode Font, Content Filters and Learning Skills Never Fails.
- Each Difficulty Slider gets the owner's own number: Prices, Sickness and Food Eaten 2x; Salary 0.5x; Bank Interest Rate 1%; Event Frequency 4x; the rest 1x.
- More Events replaces **50%** of natural events.
- Skin Tones: no preferred tone, and Chance of random skin tone on at **50**.
- Render Unicode with In-Game Fonts is on, and Use Unicode Font is off.

**Default Patches** leaves More Events at 30% and Chance of random skin tone off. Cheat Upgrades, Free and Guaranteed Cheats, and Learning Skills Never Fails are all off. Original Looks and No AI Icons are on by default, but they sit under Cheat Upgrades, so they do nothing until it is ticked.

## Keeping your B211 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B211` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B212`. That includes the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders (the new Item Slots files live in Patcher Data).

## Checked in a running game

**All of the live checks passed.** They included:

- **The e-mail drop onto the computer:** an e-mail event is read when you drop a family member on the computer. It plays once and does not play again.
- **The new e-mail hint** (#623): it names the person instead of showing "{him/her}".

## Not yet tried in a running game

- A face the same tone as the body (#624), and the gray eye white fix (#622).
- The logging additions (#625, #626).
- Exact pickups and All Children Collect Together (#627). Both are tested against the game's own code in an emulator, but neither has been seen in the running game yet.

(When first written, this section said: "Nothing in B212 has been checked in a running game yet. That is why it is a PREVIEW." The live checks above have since passed.)

## Checks

Run on the final build, from main `129dda2` (the merge of #627), on 2026-12-07.

- **Matrix and DLLs.**
  - All 32 variants are built from `129dda2`, in 8 parallel parts seeded from B211.
  - Every companion DLL is built fresh from `129dda2` with the regenerated translation limits. Their SHA-256 values are in `docs/b212-matrix-manifest.md`.
  - The identities are in `data/vf2/release-identities-B212.json`, made again by the export.
- **Translation limits** were made again from the new executables (`src/` and `work/vf2_translation_limits.json`, `b200tr_limits.h`). The patch strings did not change.
- **Release gate: RELEASE GATE PASSED.**
  - The variant identities authenticate.
  - The extracted payload passes every check.
  - The shipped defaults match the SETTINGS table.
  - No features are lost against 32 retained releases (B179 to B211).
- **Full test suite** with the release-only tests: 4,775 passed, 167 skipped, 9,522 subtests passed. Two files failed, and both were expected before the notes PR:
  - `test_island_helper_compiled` compares the executables with the committed identities. After the export made them again, it passes (8 passed).
  - `test_verify_offline_bundle_zip` ran before the B212 zip existed, so it checked the newest older zip. Against the B212 zip it passes.
- **The pin tests that skip in the release run**, run on their own with the build's executables: 211 passed and 13 skipped; Revive 406 passed.
- **Build-checkout tests** in a matrix worktree at `129dda2` (generated C++ compiles, transparent furniture drop, spa lounger, hammock, both Achiever tests): 92 passed.
- **Bundle tests** against the zip (`test_verify_offline_bundle_zip`, the README counts and the B180 GUI docs): 85 passed. The README now says 78 settings and 27 off by default.
- **Grep of the unzipped bundle (7,665 files):**
  - No "(TEST)" translation ships. The only "(TEST)" is the guard in `vf2_translation_format.py` that keeps test translations out.
  - No developer-PC paths.
  - No debug code in the patcher's Python. The only "TODO" lines are inside ICU's Thai word list.
  - `OutputDebugString` is imported by three DLLs (Custom Events, Story, Time) and by every executable, as in B211. No VF2 source calls it.
- **Imports:** every Python module of the unzipped bundle imports from the bundle itself (70 of 70).
- **Settings check** (`tools/vf2_owners_defaults_dump.py`). It presses Owner's Defaults in the bundle's patcher and in the repository's GUI, presses Default Patches, and applies each result to a copy of the game.
  - The two Owner's Defaults results are the same.
  - **Owner's Defaults:** only Content Filters, Learning Skills Never Fails, Up to 28 Children and Use Unicode Font are off (All Children Collect Together is on). More Events replaces 50%. Skin Tones has no preference, random 50. Render Unicode with In-Game Fonts is on. The sliders are 2, 2, 2, 1, 0.5, 1, 1, 1, 1, 4, 1.
  - **Default Patches:** Cheat Upgrades, Free and Guaranteed Cheats, Learning Skills Never Fails and All Children Collect Together are off. More Events is off (30%). Every slider is at 1x (and 10%).

## Download

- File: `VF2-B212-Release.zip`
- Size: 174,912,653 bytes (about 166.8 MB)
- SHA-256: `ac0206a04b253104894f22cc91dc2ffa451de5d42bbcff62963f67c71b861582`
- Built from commit `129dda2752beb77adf49ff9edecadd91b7e382c3`
