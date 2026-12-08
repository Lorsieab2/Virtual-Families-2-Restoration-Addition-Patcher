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

Only `vf2upgrades_b200.dll` and its switch `vf2upgrades.ini` (`[Patches] DetailsUpgrades=1`). No executable,
save or game data file changes, so no executable matrix rebuild is needed. Fix Vanilla Game Bugs'
`vf2outfits_b200.dll` starts it (StartFixCompanion).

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

## The rows (VV's, in dollars)

| Row | Price | What it does |
| --- | --- | --- |
| Grant Youth (-35 years, min age 5) | $50,000 | 700 age units younger, never under 100 (5 years). 5 or younger: "already full of youth", nothing paid. |
| Grant Running | $40,000 | Running (like 1Dh) goes in the first empty Likes place (CLikeList::Add's rule); a Running dislike is always removed (free when nothing else changes). Likes full: nothing paid. |
| Set Age to 18 | $50,000 | The age becomes 360 age units, as the game's own Set Age to 18 row writes it. Already 360: nothing paid. |
| Change Appearance | $5,000 | The chooser (below). |
| Upgrade Me! (the store) | - | The game's own Upgrade Me! page, exactly as before. |

Every row asks VV's question first ("Do you want to buy %s for %s? Press OK to confirm, or Cancel.") and shows
VV's result ("%s completed.", "Not enough money.", ...). The price is paid only on OK, and only when something
changes. Only a living member of the household (in the house, health above 0) can be upgraded, and a record whose
Likes or age do not look right is left untouched.

**Life stages:** Virtual Families 2 takes every life stage from the age at every draw (smaller below 280 units,
the old head from 900, college at 380 without a career), so writing the age moves the stage, as the game's own
Set Age to 18 row does.

**Grant Running:** Virtual Families 2 has no running speed of its own per person (a walk's speed is the
animation's). A family member runs (`CBehavior::RunningAround`, the treadmill) when they like running, so Grant
Running gives the like, exactly as the Virtual Villagers patcher's Grant Running does in VV2.

## Change Appearance

VV's dialog 218, without what Virtual Families 2 does not have (masks, hair-color heads):

- **Body** and **Head** pictures with < and >, drawn live from the game's own pictures in the game folder
  (`Images\highrez_bodies_final2.png`: one column per sex; `Images\bigheads00.png` / `bigheads10.png`: the
  young and old big heads, columns 0-2 male, 3-5 female). Bodies 0-49, then the Holiday outfits 50-53 whose
  Details pictures (`Images\VillagerDetailBodies\<Sex>\Body_NN\Frame00.png`) are installed. Heads 0-49.
- Random head, Random body, Random.
- **Gender presentation** and **Change sex...** through Change Sex and Gender Presentation
  (`vf2gender_b200.dll`: `B200Gender_SetPresentation`, `B200Gender_ChangeSex`, each writing its own record);
  greyed out without it.
- **Skin tone** and **Reset to birth tone** through Skin Tones (`vf2skin_b200.dll`: `B200Skin_ToneOf`,
  `B200Skin_ToneGive`, `B200Skin_ToneReset`; the masks are never changed); greyed out without it.
- **Undo changes**, **Reset to original** (Original Looks: `B200OrigLook_Get`; greyed out without it), OK, Cancel.

Nothing is written while the chooser is open, so Cancel (or Esc, or the close box) changes nothing. On OK,
VV's order: nothing changed: "The appearance is unchanged", nothing paid; a new head: "Warning: This will change
the family member's head genetics." (Cancel: nothing written or paid); a new head or body and not $5,000: "Not
enough money", nothing written. Otherwise the sex and gender presentation (free), then the $5,000 and the head
and body (Original Looks is told first, `B200OrigLook_PatcherChange`, so it is not folded into the original; the
current generation's own Family Tree entries follow; Revive and Last Names are told), then the skin tone (free).

## The log

- Grant Youth and Set Age to 18: a "Values changed" record (`B200History_Values`, How: "Grant Youth (Upgrades)" /
  "Set Age to 18 (Upgrades)").
- Grant Running: a "Cheat" record (`B200History_Cheat`, "Grant Running (Upgrades)"; Likes Running: no -> yes,
  Paid: $40,000, Running dislike removed).
- Change Appearance: an "Appearance changed" record (`B200History_AppearanceChanged`, How: "Change Appearance
  ($5,000)"); a skin tone change its own (`B200History_ToneChanged`, or Skin Tones' reset record); a sex or
  gender presentation change Change Sex's own.

## Decisions needed (owner)

1. **Prices in dollars** at VV's numbers ($50,000 / $40,000 / $50,000 / $5,000). The Prices slider and Free and
   Guaranteed Cheats do not apply to them (the DLL's switch file holds only on/off).
2. **Grant Full Mastery** (VV's second row) is left out: it was not asked for.
3. **Head look Auto / Young / Old** is left out. VF2 picks the old head by inline compares of the age with 900 at
   three draw sites; one lies inside the run Change Sex already patches, so a Head Look needs its own coordinated
   pins and file. The chooser says the head is shown young or old by age, as the game draws it.
4. **The pictures are not skin-toned** in the chooser (the tone is chosen from the list by name).
5. **A grown-up made younger than 18** by Grant Youth (any adult under 54) is asked at their own risk first
   (Story / Cheat Upgrades' words): VV has no such question; the game never makes a grown-up a child.
6. **Wording:** "family member" and "money" where VV says "villager" and "tech points"; the window's title is
   "Upgrades for <name>".
7. **No VV icons** beside the rows.
8. **Change sex... is part of OK** (Cancel undoes it too), free, like gender presentation and the skin tone.
9. **No How to use guide** entry yet.

## Evidence and checks

- `tests/test_b200_details_upgrades.py`: names, the header, the source holds no game address, the exporter's row
  and records, the loader, the release scripts, the translations template; with an executable, every pin; with
  Visual Studio, the real test build in `runtime/native/b200upgrades/upgrades_harness.cpp`.
- The pins were made from the object file's own bytes and relocations, and found exactly once in a B200 matrix
  executable (October build).

**Needs a live check:** the Upgrade Me! button opens the window and its last row the store; each row's change in
the running game (the age and life stage, Running in the Likes and the family member running); the chooser's
pictures and every button; the money shown after a purchase; the Family History lines; fullscreen.
