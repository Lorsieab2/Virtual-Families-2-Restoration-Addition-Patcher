# Details Screen Upgrades

The owner asked on 2026-12-07: "put the upgrades button that vv has in its details screen (vf2 should use its
Upgrade Me! button) to implement the following: change appearance / set age to 18 / the upgrade that makes people
up to 35 years younger / grant running", and "implement change appearance that vv does in vf 1 and 2!!!! its
really good". On 2026-12-08: "use the same defaults as vv".

The model is the Virtual Villagers patcher's Villager Details **Upgrades** window
(`native/vv2_origins_icons/vv2_origins_icons.c` and its resource script: dialog 212, `ConfirmVV2Upgrade`,
`ShowVV2UpgradeResult`; the Change Appearance chooser, dialog 218, `ShowVV2AppearanceChooser`). No game was
started for this work.

## What the game does today

`theVillagerScene::HandleMouse(int kind, ldwPoint)` (B200 desktop object file `theVillagerScene.obj`, which keeps
its symbols): for kind 3 (the button let go) inside the 90 x 90 square at the screen's top left
(`upgradeMeButton.png`), it plays sound 5Bh (`CSound::Play`, +5Eh), takes the member shown (theGameState+25CC4h,
in ebx), sets the store's page to 12h (a member with a career) or 13h (without) and switches to scene 0Fh: the
store's own Upgrade Me! page for that member.

## What the setting changes

Only `vf2upgrades_b200.dll`, `vf2headlook_b200.dll` (Head Look, started by the first) and the switch
`vf2upgrades.ini` (`[Patches] DetailsUpgrades=1`). No executable, save or game data file changes, so no
executable matrix rebuild is needed. Fix Vanilla Game Bugs' `vf2outfits_b200.dll` starts it (StartFixCompanion).

- The DLL finds `HandleMouse` by its bytes (the whole function, 361 bytes, relocations masked) and retargets its
  one `CSound::Play` call to a stub. The stub plays the sound exactly as before, then opens the Upgrades window
  for the member shown. "Upgrade Me! (the store)" returns to +63h, so the game opens its store page as before;
  anything else returns through the function's own tail (+160h), the path every other click takes, so the
  Details screen stays. If the call is not the stock one (another DLL took it), nothing is installed.
- Money: the store's own purchase (`CScrollingStoreScene::HandlePurchaseItem`) pays through the money wrapper
  (thiscall on the CMoney static: float amount, bool). The DLL finds the same two runs Time Controls proves and
  pays the same way. The balance is the CMoney static's double.
- The family: the villager manager and the Family Tree from the pins Change Sex and Original Looks share
  (`runtime/b200_looks_sites.py`), matched with any splice range as a wildcard.

`runtime/b200_upgrades_sites.py` holds every pin and constant; `runtime/tools/gen_b200_upgrades_sites.py` writes
`runtime/native/b200upgrades/b200upgrades_sites.h` and, given an executable, proves every pin is found once and
every derivation.

## The rows (VV's base prices, in dollars)

The prices below are the base prices. Each goes through the game's own price function
(`VF2ApplyPriceMultiplier`, the call every store price takes at the end of `CalcPrice`; found from the CalcPrice
pin, 156 bytes), so the Prices slider and the price cheats apply as they do in the store. With Free and
Guaranteed Cheats (the executable's `.vf2free` section byte is 1) every row is free, as in VF1 #183.

CalcPrice's multiplier stub is the patcher's own generated code, not stock: the pin (`GENERATED_PINS`) is proved
once in every patched matrix executable, and the stock B200 core has none. Where it is not found once, the DLL
still installs and charges these base prices (Free and Guaranteed Cheats still makes them free). Every other pin
is stock and required.

| Row | Price | What it does |
| --- | --- | --- |
| Grant Youth (-35 years, min age 5; grown-ups min 18) | $50,000 | 700 age units younger, never under 100 (5 years), and a grown-up (18 or older, a career or a baby on the way) never under 360 (18 years). At the floor or under it: "already full of youth", nothing paid. |
| Grant Running | $40,000 | Running (like 1Dh) goes in the first empty Likes place (CLikeList::Add's rule); a Running dislike is always removed (free when nothing else changes). Likes full: nothing paid. |
| Set Age to 18 | $50,000 | The age becomes 360 age units, as in the store's own Set Age to 18 row. Already 360: nothing paid. |
| Change Appearance | $5,000 | The chooser (below). |
| Upgrade Me! (the store) | - | The game's own Upgrade Me! page, exactly as before. |
| Grant Running to All Family Members | $1,000,000 | For the whole family (the owner, 2026-12-13: VV2's Tech screen row, ApplyVV2RunningToAll): every living family member's Running dislike is removed; the like goes in their first empty Likes place unless they like running already or the places are full. Paid once, when anyone changed (a dislike alone counts, as VV2). Result: VV2's four counts ("Granted Running to N family members.", ...). |
| All Family Members are Exactly 18 | $1,000,000 | For the whole family (VV2's ApplyVV2AgeToAll): every living family member's age becomes 360 age units, as Set Age to 18 writes it. Paid once, when anyone changed. Result: "Set N family members to Age 18." and the skipped count. |
| Money Doubler | $500,000 | VV's Tech Point Doubler, in money (the owner, 2026-12-13): every salary payment is doubled (the hourly salary and a job's pay, a career event's too, after the 4 Salary Payouts slider; never a loss). VV's picture 104; VV's checkmark while owned; owned, the button says Remove, which asks first ("Remove %s? It is not refunded, and you can buy it again later.", Virtual Families 1's words) and gives no refund ("%s was removed. No refund was issued."). Result: "%s completed." |
| Food Doubler | $500,000 | VV's Food Point Doubler: the food of each grocery bag and of the School Fund-raiser is doubled (before the Food Gained slider; capped at 2,147,483,647). Picture 105; the rest as the Money Doubler. |
| Change Appearance for All | $450,000 | For the whole family (the owner, 2026-12-13: VV2's Tech screen row and its dialog 214, without masks): for men and for women a Body and a Head cycler ("No change" first) and a Head look row (Leave as is, Auto, Young, Old, Random); the family-wide Heads (Off, Random (by sex), All Black / Brown / Red / Ginger / Blonde / Other Hair, Change Appearance's hair groups) and Bodies (Off, Random (by sex)), which gray the cyclers they replace; the Skin tone list; Undo changes; Reset to original (Original Looks' look, the Auto head look, the birth tone; asked first, applied on OK). VV's price question first. OK: nothing chosen or nobody matching says so (nothing paid); VV2's head genetics warning when a head changes; paid once, only when someone's head, body or head look changed (a skin tone alone is free); not enough money keeps the window open. Written only through the existing looks writers (as Change Appearance: the record's head and body with B200OrigLook_PatcherChange, the Family Tree, B200Revive_HeirLookChanged and B200LastNames_LookChanged; B200HeadLook_Set; B200Skin_ToneGive / ToneReset); no file of its own. A head look that cannot be kept puts the others back and nothing is changed or paid. Result: "Change Appearance for All applied to N family members." |

Every row asks VV's question first ("Do you want to buy %s for %s? Press OK to confirm, or Cancel."; Change
Appearance too, before its chooser opens, as VV's ConfirmVV2Upgrade) and shows VV's result ("%s completed.", "Not enough money.", ...). The price is paid only on OK, and only when something
changes. After a row the Upgrades window opens again (VV's detail loop), until Cancel, Esc, the window's X or the
store row; a time skip on its way goes back to the game, which runs it. Only a living member of the household (in the house, health above 0) can be upgraded, and a record whose
Likes or age do not look right is left untouched.

**Life stages:** Virtual Families 2 takes every life stage from the age at every draw (smaller below 280 units,
the old head from 900, college at 380 without a career), so writing the age moves the stage, as the game's own
Set Age to 18 row does.

**The age lived through:** the game keeps two ages, the age and the age unit lived through so far (state +8), and its
upkeep lives through every unit between them: hunger, salary, sickness, birthdays. Both rows move the two together, and
a pregnancy's age at conception with them (`PersonAgeMove`, `runtime/native/shared/person_changes.h`, shared with Custom
Events' `Age:`). Before, only the age was written, so someone made younger had no hunger, salary or birth until they
passed their old age. The store's own Set Age to 18 row is in the executable and writes only the age; while this DLL is
installed, that one write (`set_age_18`, found once in every published executable) goes to the same function. With Details Screen
Upgrades off, the store's row still writes only the age.

**Grant Running:** Virtual Families 2 has no running speed of its own per person (a walk's speed is the
animation's). A family member runs (`CBehavior::RunningAround`, the treadmill) when they like running, so Grant
Running gives the like, exactly as the Virtual Villagers patcher's Grant Running does in VV2.

## Change Appearance

VV's dialog 218, without what Virtual Families 2 does not have (masks):

- **Body** and **Head** pictures with < and >, drawn live from the game's own pictures in the game folder
  (`Images\highrez_bodies_final2.png`: one column per sex; `Images\bigheads00.png` / `bigheads10.png`: the
  young and old big heads, columns 0-2 male, 3-5 female). Bodies 0-49, then the Holiday outfits 50-53 whose
  Details pictures (`Images\VillagerDetailBodies\<Sex>\Body_NN\Frame00.png`) are installed. Heads 0-49.
  With Skin Tones on, the head and body pictures are shown in the chosen tone (it starts as the person's
  current tone) through Skin Tones' own recolor (`B200Skin_TonePicture`, the same masks and rows as in the game;
  the masks are never changed). The Holiday bodies are shown untoned.
- **Head look**: Auto (old from 45), Young, Old (below), and VV's **Random** (id 3505, as VV's
  `VVFP_AX_RANDOM_LOOK`): Young or Old, the other one when it is already one of them.
- **Head by hair color** (the owner, 2026-12-13: VV's buttons, ids 3510-3514, VV's words "Black", "Brown",
  "Red / Ginger", "Blonde", "Other" under "Head by hair color:"): a head of that hair for the sex the pictures show,
  `rows[roll % n]` and once more when that is the head now (VV's `vvfp_ax_pick_from`). The groups (`kHair`) were
  sorted by eye from the game's own 50 heads of each sex (bigheads00.png, men column 0, women column 3); every head
  is in exactly one group. Not live tested; the owner may move a head between groups.
- Random head, Random body. (Before VV parity area 4, 2026-12-12, id 3505 was a "Random" that rolled the head and
  body together; VV's 3505 is the head look's Random, and no help text promised the other, so it was replaced.)
- **Gender presentation** and **Change sex...** through Change Sex and Gender Presentation
  (`vf2gender_b200.dll`: `B200Gender_SetPresentation`, `B200Gender_ChangeSex`, each writing its own record);
  not shown at all without it (as VV's `sex_change_ui.h`), never greyed out. Change sex... asks VV's Yes / No question (No the default; the Story / Cheat Upgrades
  page's words with VV's "not by OK or Cancel, and Undo changes does not undo it") and is made at once.
- **Skin tone** and **Reset to birth tone** through Skin Tones (`vf2skin_b200.dll`: `B200Skin_ToneOf`,
  `B200Skin_ToneGive`, `B200Skin_ToneReset`; the masks are never changed); greyed out without it.
- **Undo changes**, **Reset to original** (Original Looks: `B200OrigLook_Get`; greyed out without it), OK, Cancel.
  Reset to original with no original known says VV's "Original look not known. Nothing was changed."; an original
  of the other sex asks the Change sex question first (No: nothing changes) and changes the sex at once.

Nothing is written while the chooser is open, except a Change sex answered Yes (made at once), so Cancel (or Esc,
or the close box) changes nothing else. On OK, VV's order: nothing changed: "The appearance is unchanged", nothing paid; a new head: "Warning: This will change
the family member's head genetics." (Cancel: nothing written or paid); a new head or body and not $5,000: "Not
enough money", nothing written. Otherwise the gender presentation (free), then the $5,000 and the head
and body (Original Looks is told first, `B200OrigLook_PatcherChange`, so it is not folded into the original; the
current generation's own Family Tree entries follow; Revive and Last Names are told), then the skin tone (free).
A head look change is priced like a head or body change (as VV and VF1 do).

## Head Look (`vf2headlook_b200.dll`)

Like VV's head look and VF1's `vf1headlook`. The game picks the old head by three inline compares of the age with
900 (`cmp age,384h`): in DrawVillager, DrawDetailVillager and DrawEventVillager. The DLL replaces each compare
(only the compare: 10 or 11 bytes) with a jump to a stub that compares the drawn age instead (Auto: the real age;
Young: 0; Old: 900) and goes back to the stock flag reader (`cmovge` / `jl` / `cmovge`). The age itself is never
written.

- Pins: `runtime/b200_headlook_sites.py`; `runtime/tools/gen_b200_headlook_sites.py` proves with capstone that each
  splice is whole instructions, a compare, then the flag reader, and writes
  `runtime/native/b200headlook/b200headlook_sites.h`. Found exactly once in all 32 B212 matrix executables.
- **Change Sex:** the DrawVillager compare lies inside the shared `dv_sex` pin (`runtime/b200_looks_sites.py`,
  +2Bh, 11 bytes). Change Sex's own splices (+0Fh, 7 bytes, and the detail/event ones) never overlap the head look
  sites. The shared pin now wildcards the head look bytes, and Head Look matches the shared pins with their splice
  ranges wildcarded, so the two DLLs start in either order. Each writes only after checking its own site holds the
  stock bytes; all three splices are installed or none.
- The looks are kept per person in a sidecar beside the save (`looks_common.h`'s store, "VFP HEAD LOOK 1"), and
  follow renames like Original Looks.

## The Doublers

- `vf2upgrades_b200.dll` does the doubling, so the published executables stay as they are (the owner's branch did it in
  the generated executable, which was superseded before a release: its base object files are lost). Five branches are
  retargeted, all or none (`runtime/b200_upgrades_sites.py` DOUBLER_PINS): the hourly salary and AdvanceCareer's pay
  (CMoney::Adjust), the grocery bag and CEventTheSchoolFundraiser::ImpactGame's tail jump (CFoodStore::Adjust), each
  handler doubling a gain and then calling what the game called (the Salary Payouts and Food Gained sliders' own code,
  so both stack); and the first reset with no argument at the end of `theGameState::Init` (a new family, Start Over),
  which clears both. Each run must be found once, all must name the game's one CMoney and one CFoodStore, both salaries
  must go to one routine and both foods to one, and each target must be in the executable; else nothing is retargeted,
  the two rows refuse ("The Doublers do not work with this version of the game.") and `vf2upgrades.log` says so.
- Per save: `Virtual Families 2 Patcher Data\Doublers\<save file>.dat`, 48 bytes ("VF2DBLRS", version 1,
  "VF2B200", the size, the save's FNV-1a 64 hash and size, the bits, the FNV checksum), b200slots' rules: the DLL
  chains theGameState's Load (+34h) and Save (+38h) vtable slots as the layers and slots DLLs do (the vtable found
  through the constructor pin `gs_ctor`, the slots' stock functions proved by `gs_load` and `gs_save`). A save writes
  the file only while a Doubler is owned; the game's rotation of the save to slot + 20 moves the file with it; a load
  reads this save's file, else the backup's when it names the save. `src/vf2_copy_slot.py` reads it
  (`SIDECAR_FOLDERS`), so Copy, Move, Rename, Delete Player Slot, Game Speed and Back Up / Restore Saves carry it.

## The log

- Grant Youth and Set Age to 18: a "Values changed" record (`B200History_Values`, How: "Grant Youth (Upgrades)" /
  "Set Age to 18 (Upgrades)").
- Grant Running: a "Cheat" record (`B200History_Cheat`, "Grant Running (Upgrades)"; Likes Running: no -> yes,
  Paid: $40,000, Running dislike removed).
- Change Appearance: an "Appearance changed" record (`B200History_AppearanceChanged`, How: "Change Appearance
  ($5,000)", plus "; Head look: Auto -> Old" when it changed); a skin tone change its own (`B200History_ToneChanged`, or Skin Tones' reset record); a sex or
  gender presentation change Change Sex's own.
- The whole family's rows: each family member changed has their own record (Grant Running to All Family Members: a
  "Cheat" record, "Grant Running to All Family Members (Upgrades)"; All Family Members are Exactly 18: "Values
  changed", "All Family Members are Exactly 18 (Upgrades)"), and the purchase one more "Cheat" record for no one
  (Paid, Family members changed, Running granted / dislikes removed, Money before -> after); Cancel, not enough money
  and nothing to change are "Purchase cancelled" / "Purchase refused" records.
- The Doublers: a "Cheat" record for no one ("Money Doubler" / "Food Doubler": Paid, Money before -> after, "Money
  Doubler: off -> on"; a removal "Removed: ..." and "on -> off"); Cancel, not enough money and a game without
  the code they need are "Purchase cancelled" / "Purchase refused" records.
- Change Appearance for All: each family member changed has one record of their own (an "Appearance changed"
  record, How: "Change Appearance for All", plus "; Head look: Auto -> Old" when it changed; a head look alone: a
  "Cheat" record, "Head look: Auto -> Old"; a skin tone: Skin Tones' own record, as Change Appearance), and the
  purchase one more "Cheat" record for no one (Paid, Family members changed, Money before -> after). Cancel (on the
  price question, the head genetics warning or in the window), not enough money, nothing chosen, nobody matching and a
  head look that could not be kept are "Purchase cancelled" / "Purchase refused" records.

## Decisions needed (owner)

1. **Grant Full Mastery** (VV's second row) is left out: it was not asked for.
2. **The preview's tone** is the one picked in the chooser (it starts as the current tone); the Holiday bodies are
   not toned; GDI+ may apply a PNG's gamma, so the preview's shades can differ slightly from the game's.
3. **Head Look starts with Details Screen Upgrades** (same setting, no row of its own); its rename hooks are
   best-effort (if another DLL holds them, a renamed person's look is matched again by the roster).
4. **A grown-up is never made younger than 18** by Grant Youth (the owner, 2026-12-13): a grown-up (18 or older, a
   career or a baby on the way) under 53 becomes 18, as Virtual Families 1's DuYouthTarget; one already 18 or under is
   "already full of youth", nothing paid. VV has no grown-up floor (min age 5 for everyone), but the game never makes
   a grown-up a child. It used to ask "at your own risk" (Story / Cheat Upgrades' words) and then allow it.
5. **Wording:** "family member" and "money" where VV says "villager" and "tech points". The window and its message
   boxes are titled "Villager Upgrades", as VV's and Virtual Families 1's (the owner, 2026-12-13; it was "Upgrades for
   <name>", and its boxes "Upgrades").
6. ~~**No VV icons** beside the rows.~~ Superseded 2026-12-13 (the owner: VV's icon and checkmark beside each
   upgrade): each row has VV's picture (VV2's dialog 212: Grant Youth, Set Age to 18 and Change Appearance 106,
   Grant Running 108) at x 8, its words from x 40, and VV's checkmark badge (109) on the picture of the first three
   rows, as dialog 212 has it. VV shows the badge only on an owned Tech or Food Point Doubler, never on a Villager
   Upgrades row (vv2_origins_icons.c:341-350), so here it is always hidden. The icons are VV's assets/origins files,
   byte for byte (`runtime/native/b200upgrades/origins`, `data/origins_icons_source.json`), built into the DLL by
   `b200upgrades.rc` under VV's resource numbers.
7. ~~**Change sex... is part of OK** (Cancel undoes it too), free, like gender presentation and the skin tone.~~
   Superseded 2026-12-12 (VV parity, area 4 A3): Change sex... asks Yes / No and is done at once, as VV and
   Virtual Families 1; still free.

## Evidence and checks

- `tests/test_b200_origins_icons.py`: the icons byte for byte, the resource file and the build; the harness's
  `icons` shows the window's pictures and hidden badges as it opens.
- `tests/test_b200_details_upgrades.py`: names, the header, the source holds no game address, the exporter's row
  and records, the loader, the release scripts, the translations template; with an executable, every pin; with
  Visual Studio, the real test build in `runtime/native/b200upgrades/upgrades_harness.cpp`.
- The pins were made from the object file's own bytes and relocations, and found exactly once in a B200 matrix
  executable (October build).

**Needs a live check:** the Upgrade Me! button opens the window and its last row the store; each row's change in
the running game (the age and life stage, Running in the Likes and the family member running); the chooser's
pictures, their tone and every button; the head look on the house screen, the Details screen and the event
pictures, with and without Change Sex; the prices with the Prices slider and Free and Guaranteed Cheats; the money shown after a purchase; the Family History lines; fullscreen.
