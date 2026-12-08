# Skin Tones (vf2skin_b200.dll): design, pins and evidence (emulated; no live test yet)

The owner's decisions (2026-11-26, the same as the Virtual Families 1 patcher's): ten tones, S1 Porcelain to S10 Ebony,
plus Game's own (the game's own skin; *superseded 2026-12-04: now "Default/Base Game", tone 1 of eleven, below*). All bare skin is toned (face,
neck, arms, hands, legs, feet, bald scalps), and of the baby art only the held baby. One file per save, never a save
field. Random tones for founders, arrivals, candidates and everybody already in a family when the setting is first on;
babies inherit by the Virtual Villagers rule. The picker is the patcher's Tools > Skin Tones... window; each change is an
"Appearance changed" record in the Family History log. The masks ship as shape-only pictures. On by default, in Select
All and Owner's Defaults. *Superseded (owner, 2026-11-28):* off by default for players, ticked by Select All and
Owner's Defaults, the same as the Virtual Villagers patcher. *Superseded (owner, 2026-12-08, "use the same defaults
as vv"):* Select All leaves it off, as the Virtual Villagers patcher's Select All does; Owner's Defaults ticks it.

**Offered again (owner, 2026-11-30): the release after B210, a "(PREVIEW)" release so the owner can check the tones
in the game, offers Skin Tones with the masks as they are.** `HELD_FOR_NEXT_RELEASE` is `False`; the switch stays.
What changed with it (the owner's 2026-11-28/29/30 decisions, the same as the Virtual Families 1 patcher's #105):

- **The look is the Virtual Villagers patcher's final one** (its `src/vv_skin_tone_art.py` and `src/vv_skin_tones.py`
  at b13c2a2f), number for number: the colours Porcelain #f2cfcf, Fair #e1bd9c, Light golden #d4aa7f, Light olive
  #c19b6b, Copper #bf7e4e, Warm brown #a46d43, Medium brown #885834, Deep brown #69442a, Dark #4a2d1c, Ebony #2b1b12;
  the 2nd, 50th and 98th percentiles of the skin's OKLab lightness (now per person, below); SHADING 0.65, L_FLOOR 0.14,
  L_CEIL 0.985, GIVE 0.3, CHROMA_FLOOR 0.78, SHADOW_CHROMA 0.22; and the sheen on the lit half of every tone
  (SHEEN_MAX 0.15, SHEEN_POWER 0.9, SHEEN_CHROMA 0.15). `src/vf2_skin_art.py` is the Python copy;
  `runtime/tools/gen_b200_skin_tables.py` makes `skin_tables.h` from it; the DLL's `MakeRow` counts each person's skin
  colours, sorts them, takes the percentiles, searches for the middle and shades each colour (`pow` from the static
  CRT for the sheen). This replaces the earlier fixed-anchor recolour (`vfskin.recolour`).
- **A face is the same tone as the body** (2026-12-06, the same as the Virtual Families 1 patcher): the Virtual
  Villagers patcher takes the percentiles over a whole row of cells. Head, body and Holiday rows' skin is spread
  differently, so the same tone came out up to 0.025 lighter on some than on the portrait body, and a big-head row
  holds two people, so one was shaded from the other's skin (Rosella Fischer's portrait: face 0.887 against a row
  median of 0.859, about 0.04 lighter than her neck, arms and legs). Now each PERSON is shaded once for all their frames: one mapping per person per row, so a colour is toned the
  same in every frame and nothing flickers as they walk or turn. A person is a head row (one head's twelve
  views), a body, action or sitting row (one outfit's frames), or one of a big-head row's or portrait row's two
  people; a Holiday frame or portrait body is its own (`PEOPLE_ACROSS` in `vf2_skin_art.py`, `SkinColumns` in b200skin.cpp, with each sheet's columns). The
  person's 2nd and 98th percentiles set the reach, and the middle (the lightness that maps to the tone's colour) is
  found by a 24-step search (`middle`, `SkinAnchorSteps`) so that the person's frames, every frame counting alike,
  average the tone's lightness plus `MEAN_ABOVE[tone]` over their solid skin (shares of 128 or more; all when none).
  A frame with fewer than `FRAME_FULL` (10) counted skin pixels counts in proportion, so a hand at a frame's edge
  does not weigh as much as a whole face. `MEAN_ABOVE` is the same in both Virtual Families games (from -0.017 for
  Porcelain to +0.027 for Dark: the portrait body's own average under the old row median). Every group of heads,
  bodies, poses, Holiday frames and portraits now averages within 0.0063 of the portrait body at every tone; one view of a
  person can still sit apart from the rest of their row, as the game's own art has it (VF1 male_heads10 row 22's
  side view: a Virtual Families 1 head, +0.17 at Medium brown, its person +0.003).
- **Soft masks** (the Virtual Villagers patcher's soft cuts, 2026-11-30): a mask may be an 8-bit grey picture; a pixel's
  share of the tone is min(255, ceil(mask x 255 / sprite alpha)); a share under 255 blends the toned colour over the
  game's own (round((toned x share + own x (255 - share)) / 255)); only shares of 128 or more count in the person's
  percentiles (all of them when none does). The shipped masks are still black and white (1-bit), which behave exactly
  as before; a 1-bit mask stays 1 bit a pixel in memory.
- **Preferred skin tone**: the `skin_tones` row's Settings... window (No preference, S1..S10; saved in the patcher's
  settings file; the preset buttons leave it alone; `--skin-tone-preference 0-10` on the command line, kept as it is
  when omitted). The patcher writes `vf2skin_preferred.txt` ("0".."10") beside the DLL while Skin Tones is on and
  removes it otherwise; the DLL reads it at start (`B200Skin_Status.preferred`, status version 2). With a tone, 80 in
  100 randomly made family members get it and the rest one of the other nine; babies always inherit.
- **The description** carries the owner's genetics note word for word (the Virtual Villagers patcher's).
- **The "?" preview**: the row's "?" and the Preferred skin tone's "?" show a woman and a man standing and facing you
  (the event picture's pose) in all ten tones, made at run time in a background thread from the vanilla game folder
  chosen in the window and the shipped masks (`vf2_skin_art.preview`); nothing of the game's art ships.
- **Masks from the workbench**: `runtime/tools/vf2_skin_masks_from_workbench.py --workbench "<workbench>\VF2"
  [--write]` rebuilds the 14 stock masks and the 16 Holiday masks (and masks.json, and its GUI copies) from the
  workbench's `layers\<sheet>\Skin mask.png` alpha: 1-bit when the alpha is only 0 and 255, 8-bit grey when it is
  soft; a wrong size is refused. On the workbench as of 2026-11-30 every mask comes out byte for byte the shipped one.
- No executable change: the 32 matrix executables already carry the `.vf2skin` byte and loader.

*Superseded:* **Held for the next release (owner, 2026-11-28): B210 does not offer Skin Tones.** The owner first hand-edits the
skin mask pictures (the GIMP files). One switch, `HELD_FOR_NEXT_RELEASE = True` in `src/vf2_skin_tones.py` (and its
`work/` copy), makes the exporter (`skin_tones_held()` in `work/export_offline_patch_bundle.py`) leave out the
`skin_tones` setting row, the DLL, the ini, the mask pictures and the `.vf2skin` post-asset toggle, and makes the
Tools tab leave out the Skin Tones... link, its "?" and its How to Use topic. B210's 32 executables (built from
068cb63) still carry the dormant byte and loader; nothing sets the byte, so it stays 00 as built and the loader does
nothing. The patcher still reads, copies, moves and backs up a Skin Tones file a save already has. All the code, the
DLL source and its tests stay; set the switch to False to offer Skin Tones again.

**The eleven tones (owner, 2026-12-04; the Virtual Villagers patcher's #910, its `docs/skin-tones/tone-rules-2026-12-04.md`):**

- **Default/Base Game is a tone.** The game's own skin (stored 15, as before) is named "Default/Base Game" wherever a
  player sees it ("Default/Base Game is my suggestion") and is FIRST on the scale ("i think default should be skin tone
  1, then porcelain etc."): rank 1 Default/Base Game, rank 2 Porcelain ... rank 11 Ebony
  (`vf2_skin_tones.rank` / `tone_at` / `scale`, the DLL's `Rank` / `ToneAt`). Every list shows them in that order.
- **Inheritance** is the head rule on ranks: 95 in 100 the parents' average rank + rand(3) - 1, held to 1..11; 5 in 100
  any of the eleven; a parent with no tone counts as the other; twins and triplets copy the first (`inherit`, `Inherit`).
- **Random people** (founders, spouses, adoption, visitors, candidates, the family the first time): any of the eleven,
  or the Preferred skin tone 4 in 5 and one of the other ten otherwise (`random_tone`, `RandomTone`). The Preferred skin
  tone may be Default/Base Game (`vf2skin_preferred.txt` "15").
- **Random inheritance**: a tick and a "Chance of random skin tone" slider (1-100) in the Settings window, written as
  `vf2skin_random_inheritance.txt` ("0" off, "1".."100", `--skin-tone-random-inheritance`); that share of babies get any
  of the eleven, rolled once at the conception (`newborn`, `Newborn`). Status version 3 adds `randomPercent`.
- **Defaults**: Default Patches sets No preference with Random inheritance off; Owner's Defaults sets No preference
  with Random inheritance on at 50 (the owner, 2026-12-04, first at 100: "my entire village to roughly be equal across all skin tones including default"; then: "maybe for owners defaults there should be a 50:50 random:head inheritance chance.").
  Select All leaves both as they are.
- **The row's red IMPORTANT line**: "IMPORTANT: Before patching, please check Settings beside this patch's name to
  configure how skin tones work in-game." (`SETTINGS_IMPORTANT_ENDINGS`).
- **Free**: a skin tone change costs nothing ("Changing tone gender appearance is free"); the Skin Tones window and the
  reset export charge nothing.
- **Recorded**: the Family History DLL's Birth record has a "Skin tone" line under the child (the tone rolled at the
  conception, when the Skin Tones DLL is loaded); every change is an "Appearance changed" record ("Old skin tone" /
  "New skin tone"); Picture Studio offers Default/Base Game and the ten.
- **Old saves keep their tones**: the stored numbers did not change, so a file written before reads exactly as it
  did (`tests/test_vf2_skin_tones.py`, the migration test); only a birth tone of 15 is new (a file with one is set
  aside by an older DLL).

**Porcelain (owner, 2026-12-04, as the Virtual Villagers patcher's #910, commit 57c45ccb4):** Porcelain's lit skin is
#fbe3d7, shaded like every other tone, and its shadows take the pink of the earlier Porcelain #f2cfcf:
`SHADOW_TINT = {"Porcelain": "#f2cfcf"}` in `src/vf2_skin_art.py` (and its `work/` copy) blends the chroma and hue
toward the tint's by the pixel's shadow depth (0 on the lit half, 1 at the row's darkest); lightness is untouched. The
DLL does the same (`runtime/native/b200skin/skin_tables.h` carries each tone's hue, a tint flag, the tint's chroma and
the hue turn, from `runtime/tools/gen_b200_skin_tables.py`).

**The newest masks everywhere (owner, 2026-12-04: "Use the newest masks for everything even picture studio"):** there
is one mask set, `patcher_assets/skin_masks` (the exporter ships it as `payload\SkinTones\Skin Masks`), and every
toned picture reads it: the DLL, the Skin Tones preview and the Picture Studio (both through `vf2_skin_art.Toner`).
There are no painted per-tone layers in VF2; every tone is made from the mask. The masks are fixed from the owner's
descriptions (`docs/skin-tones/fixing-masks-from-descriptions.md`).

## Reset to birth tone (for Change Appearance's "Reset to Original")

    int  __cdecl B200Skin_ToneReset(int slot);       // household slot 0..29: 1 when the birth tone is kept now
    const char *__cdecl B200Skin_ToneName(int tone); // "Copper", "Default/Base Game" (15, or 0)

`GetModuleHandleW(L"vf2skin_b200.dll")` + `GetProcAddress`, the Virtual Villagers patcher's `VvfpSkinToneReset`. Every
entry of that person gets their birth tone (1..10 or 15) back; 0 when Skin Tones is not installed (or the save's file
is shut), the slot holds nobody, or no birth tone is kept. When the shown tone changes it calls the Family History
DLL's `void __cdecl B200History_ToneChanged(int slot, int oldTone, int newTone, int how)` (how 1 = "Reset to birth tone"; the log's English words live in the Family History DLL), which writes an "Appearance changed" record.
Free.

## What the player sees

- Every family member drawn in their tone: in the house (walking, every action, sitting, the Holiday outfits 50 to 53
  too), the Details, Adoption and marriage proposal portraits (the big heads, the older look from 45, and the big
  bodies, Holiday portrait bodies too), an event pop-up's and the main screen's portrait, the Family Tree (the dead and
  those who left too, and Revive's revived family members shown under the current spouse) and the menu's family. The
  babies a mother holds (carrying.png cell 3, once per baby) are drawn in the babies' tone. Hair, eyes, lips and
  clothes stay the game's own.
- Tools > Skin Tones... (the game closed): one row per family member at home with Default/Base Game, S1 Porcelain
  ... S10 Ebony, and Reset to birth tone. The save folder is backed up first ("(before skin tones)"); each change appends an
  "Appearance changed" record ("Old skin tone" / "New skin tone", "How: Skin Tones window") to the slot's Family History.

## Who gets which tone

| Who | Tone | Where in the code |
|---|---|---|
| A family with no tones file (the patch is new, or the file was lost) | everybody in the house and every Family Tree entry of every generation: a random tone, also their birth tone | `AfterLoad` -> `Reconcile(true)` |
| Founders, adopted children, spouses, visitors, Adoption and proposal candidates (household villager records) | random | `Newcomer` |
| A baby | rolled once at the conception (Impregnate makes the babies' records hidden in theGameState +25AB0h): with Random inheritance, its chance of any of the eleven; else, on ranks, 95% `(father + mother) / 2 + rand(3) - 1` held to 1..11, 5% any of the eleven; a parent with no tone counts as the other; twins and triplets copy the first baby | `BabiesMade` -> `Newborn`, from the two conception calls |
| A copy the game makes of someone (Next Generation's adult heir) | theirs | `Newcomer` |

Vanilla VF2 writes a head-inheritance rule and then throws it away (CVillager::Init); the owner chose the Virtual
Villagers / Virtual Families 1 rule for the tone regardless. The random numbers are the DLL's own (xorshift32 seeded
from the clock), never the game's rand(). The father is the household villager whose head and body Impregnate is
given (the mother's spouse first), as the Family History DLL finds him.

## Loading (its own setting byte, from B210)

Every executable built from B210 on carries a dormant `.vf2skin` byte (0 as built) and one loader line in the
theGame::Init wrapper, right after the Family History DLL's: with the byte 1 it loads
`Virtual Families 2 Patcher Filesf2skin_b200.dll` and calls `B200Skin_Startup()`, which reads its own setting
(`vf2skin.ini`, `[Patches] SkinTones=1`). It does not need the Family History log. The exporter's post-asset toggle
sets the byte, and its records for the DLL, the ini and the masks require only `skin_tones`; a build without the
loader (B209 and earlier) has no SkinTones contract and gets no records. (#535 first had the Family History DLL
load it; superseded.) The DLL loads before Store Refresh, Outfit Pictures, Title Box, Unicode Text, Translations
and Revive, whose resolvers are proved to find their pins with its writes in place. With the Family History log
off, the Skin Tones window still changes tones; it adds an "Appearance changed" record only to a log that exists.

## How it draws

Every cell draw of a person ends in ldwGameWindowImpl::BlitRectWithAlpha (entry hook, 9 bytes stolen). While a toned
person is drawn, a blit from a sheet of people (found by its SDL surface in the image table's grid, +2Ch) is given a
kept copy of that one row with the skin recoloured person by person by the approved OKLCh method (skin_tables.h), and the
rectangle moves to the copy's row; a Holiday frame or portrait body (its own one-cell picture; the ids are read from
the generated helpers' tables) gets a recoloured copy of the picture. At most 96 MB of copies are kept, least recently
used first; a failed SDL_CreateRGBSurface draws the game's own row.

| Draw | Hook | The person |
|---|---|---|
| The house and the menu's family | CVillagerManager::DrawVillager entry | the slot argument |
| The held babies | DrawCarriedItems' two calls in DrawVillager | the first reserved baby's tone, only on carrying.png cell 3 |
| Details, Adoption, proposal | CVillager::DrawDetailVillager entry | `this` |
| Event pop-up, main screen portrait | CVillager::DrawEventVillager entry | `this` |
| Family Tree | DrawParent / DrawChild entries, told by the return address: DrawFamily's parent calls (record in ebx) and child call ([ebp+10h] + 1B8h + edi) | the tree entry: its villager slot while the name and sex are theirs, else the person who holds that place |
| Revive's revived member (B210 code calls DrawParent itself) | the same entry, any other return address | the B200Revive_Members entry with that sex, head and body |

## Memory room in the 32-bit executable

The B209 executables are not large-address-aware: 2 GB of user space. Every picture in the build's Images folder,
decoded at 32 bits a pixel, is 910 MB even counting the duplicate copies kept in subfolders the game never loads; the
game holds far less at once. With the 96 MB cap on kept rows and 7.8 MB of decoded masks the worst case stays near
1.0 GB. The rows are separate surfaces of 0.2 to 1 MB each (no large contiguous block), and an allocation that fails
only means that one draw is the game's own.

## The masks

`patcher_assets/skin_masks`: 1-bit pictures (white = skin), no game pixel. The 14 sheets are the workbench's finished
`layers\<sheet>\Skin mask.png`. The Holiday outfits (bodies 50 to 53: 448 frames and 8 portrait bodies, the patcher's
own art as the B209 build installs it, the same in all 32 variants) were made with the workbench's own method
(`vfskin.skin_mask`) run on each stock sheet with the four outfits added as rows 50 to 53; the same run reproduces the
approved stock masks to 99.98% or better (masks.json, `method_agreement_with_approved_stock_masks`). The DLL uses a mask
only when the game's file is the very file it was made from (size and FNV-1a 64 in skin_masks.h).

## The file

`<save folder>\Virtual Families 2 Patcher Data\Skin Tones\<save file>.dat`: "VF2SKIN\0", version 1, "VF2B200\0", the
size, the save's FNV-1a 64 and size, generations, parent 1's slot and sex, up to 400 entries of 64 bytes (slot, sex,
stored name, tone 0/1..10/15, birth tone 0/1..10/15, head, body, two tree places, person number), FNV-1a 64. Written after
theGameState::Save (temp file, then replace), rotated with the save (N -> N+20); after a load the save's own file, else
the backup's, else another file of the same family; an unreadable file is renamed `.unreadable-<k>.dat`; a file another
program holds is left alone and nothing is toned or written for that save. Copy / Move / Delete Player Slot, Rename
Family, Game Speed and Back Up / Restore carry and re-key it (vf2_copy_slot.SIDECAR_FOLDERS).

## For Revive (vf2revive_b200.dll)

    int B200Skin_ToneOf(int slot);                       // at the death: tone | birth << 8; -1 when off or nobody
    int B200Skin_ToneGive(int slot, int tone, int birth); // after the revival, in the new slot: 1 when given

`GetModuleHandleW(L"vf2skin_b200.dll")` + `GetProcAddress`. Give(slot, 0, ...) is refused: the revived villager is then
a newcomer (a random tone). A revived member drawn under the current spouse needs nothing more from Revive than
`B200Revive_Members` (it already exports it).

## Evidence

- `runtime/tools/gen_b200_skin_sites.py`: 26 pins on the B209 core (capstone + pefile), every derivation, every hooked
  call reaching its function (directly, through B209's jmp thunk, or Cheat Upgrades' pregnancy wrapper), the stolen
  bytes whole and position independent, the image table and the Holiday helpers' tables; all 32 B209 matrix
  executables resolve.
- `tests/test_b200_skin_tones.py` (Unicorn, the real DLL on the real B209 core, at the link address and relocated):
  the install writes exactly the planned jmps and calls and every code page and the trampolines are made
  PAGE_EXECUTE_READWRITE; setting off changes nothing; an executable it cannot prove is left alone; the real scan
  resolves; Game's own draws the game's own; the house heads (young and older look), bodies, actions and sitting, the
  portraits' big heads and bodies, the Holiday frames and portrait bodies, the tree's parents, a child (alive and dead)
  and a revived member, the held babies (cell 3, twice for twins) are recoloured exactly on the mask's skin, every other
  pixel the game's own, the skin the approved recolour to one level; a modded sheet and a broken mask are drawn as the
  game draws them; first-load random tones kept across save and load; 60 conceptions through both calls (twins copy,
  the rule), a Game's own parent; renames; newcomers and copies; a damaged file set aside, a shut file left alone, the
  backup rotated; Revive's two exports; the companions loaded after this DLL still resolve with its writes in place;
  the masks are a fresh run of the mask tool.
- `tests/test_vf2_skin_tones.py`, `tests/test_vf2_skin_tones_window.py`, `tests/test_sidecar_rekey.py`: the patcher's
  window, the file reader and writer, the log record, and the slot tools carrying the file.

## Not proven (needs the live game)

1. Real-PC time of a sheet's first use (hashing the sheet file, decoding its mask: tens of ms) and of a first row.
2. Real SDL surfaces (the copies are SDL_CreateRGBSurface surfaces in the sheet's own format; proven on emulated ARGB).
3. The anim tables: the emulation hands each draw the grid and cell; in the game they come from Assets\anims.dat.
4. The menu's family draws through DrawVillager like the house (one caller, CSceneManager::EndScene); not drawn in the
   emulation as a separate scene.
5. Two Family Tree people with the same name and sex in neighbouring generations, not the same person, with the same
   head and body could share a tone (the heir rule, as Virtual Families 1).
6. The patcher's own pictures (Family Tree Maker, Picture Studio, the store's previews) still show the game's own skin.
   *Superseded:* the Picture Studio's people pictures are toned through `vf2_skin_art.Toner`, with the same masks as
   the DLL (the owner, 2026-12-04: "Use the newest masks for everything even picture studio").
