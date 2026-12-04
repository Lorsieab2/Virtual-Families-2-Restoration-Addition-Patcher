# Fixing the skin masks from the owner's descriptions (Virtual Families 2)

This is how the shipped skin masks in `patcher_assets/skin_masks/` were fixed on 2026-12-03 and 2026-12-04, from the
owner's outfit and head descriptions (`docs/skin-tones/outfit-and-head-descriptions.md`) and the owner's later rules.
Anyone can repeat it from this repository, the Skin Tones workbench and a vanilla copy of the game. The same
scripts are in the VF1 patcher (`tools/`), with the same document for VF1.

## Inputs

| Input | What it is | Committed here? |
|---|---|---|
| `docs/skin-tones/outfit-and-head-descriptions.md` | the owner's descriptions of the VF2 outfits and heads, word for word | yes |
| the workbench's `VF2` folder | `layers\<sheet>\Skin mask.png` for each sheet: white, the skin is its ALPHA (the masks the patcher shipped before this fix) | no (the owner's workbench) |
| the vanilla game's `Images` folder (the runtime payload) | the game's own sheets (`male_bodies00.png`, ...), read only | no (game art is never committed) |
| `runtime/tools/skin_masks_from_descriptions.py` | turns the descriptions into fixed masks | yes |
| `runtime/tools/vf2_skin_masks_from_workbench.py`, `runtime/tools/skin_mask_rules.py` | the patcher's own tool that builds the shipped masks from a workbench (soft 8-bit; eye whites and old heads) | yes (unchanged) |
| `runtime/tools/skin_mask_previews.py` | before/after pictures, difference maps and the containment check | yes |
| `src/vf2_skin_art.py` | the patcher's recolour, used by the previews | yes |

No script reads or writes a path of its own: every folder is a command-line argument. Nothing is written to the
workbench, the game or any GIMP (.xcf) file.

## The sheets

Every VF sheet has 50 rows; a row is one outfit (bodies) or one head.

| Sheet | Columns | Cell | Notes |
|---|---|---|---|
| `male_bodies00`, `female_bodies00` | 32 poses | 91 px | walking, standing, ... |
| `male_actions00`, `female_actions00` | 15 poses | 91 px | |
| `male_sit00`, `female_sit00` | 9 poses | 91 px | |
| `highrez_bodies_final2` | 2 | 164 px | column 0 men, column 1 women |
| `male_heads00/10`, `female_heads00/10` | 12 turns | 56 px | 00 young, 10 old (same row = same person) |
| `bigheads00/10` | 6 | 99 x 94 px | columns 0-2 men, 3-5 women |
| `carrying` | 13 | 56 px square | 7 rows; the carried baby is row 0, cell 3 |

The `Holiday` masks are copied as they are: the descriptions and the rules below do not cover them.

## The idea: anatomy and the description, never colour alone

The old masks were made by a colour rule, so they paint anything skin-coloured (a peach print, a tan collar) and
miss skin that is lit yellow or very pale. The owner described what each problem outfit and head really is. The
script turns each description into region rules, and every rule is held by **anatomy**:

- **Bodies.** In one pose, every outfit has the same body in the same place. At each pixel of a pose, the *share of
  the other outfits* (never the outfit being decided) whose mask is skin there tells what the place is: hands and
  the neck are skin in nearly all outfits (share >= 0.6, the "core"); the torso is cloth in nearly all of them.
- **The anchor test.** A pixel looks like skin only if its colour (OKLab) is close to the colour the other outfits'
  skin has at that very spot (distance < 0.08).
- **Heads.** Faces differ between rows, so a head grows only from its own skin, into touching pixels of the same
  material, inside the *face envelope* (spots where at least 30% of the other heads, same sheet and same turn, are
  skin).
- **When the description does not settle a pixel, it is left exactly as it was and listed** in `review list.txt`.

Every change adds or removes whole pixels. A pixel no rule touches keeps its mask value exactly. Nothing is added
outside the sheet's own opaque pixels.

## The region rules

The rules are the same as in the VF1 document (`KEEP`, `HANDS_NECK`, `ADD_HANDS`, `TORSO_CLOTH`, `PRINTS`, `SOCKS`,
`SKIRT_CLOTH`, `LONG_SKIRT`, `FLAG_TORSO` for bodies; `GROW_FACE`, `GROW_SCALP`, `KEEP` for heads; `GROW_FACE` on the
carried baby), and the script's docstring describes each. Bodies rules apply to that row on bodies00, actions00,
sit00 and that sex's column of highrez_bodies_final2. Head rules apply to heads00, heads10 and that sex's columns of
bigheads00 and bigheads10. The patcher's eye-white and old-head rules (`runtime/tools/skin_mask_rules.py`) run again
afterwards, in step 3.

**VF2's rows** (the description in brackets):

| Row | Rule | Description |
|---|---|---|
| man 2 | KEEP | brown T-shirt, camo cargo shorts, sandals |
| man 24 | KEEP | mustard hooded jacket, olive shorts, white socks |
| man 34 | KEEP | white T-shirt, blue collar |
| man 38 | KEEP | white jumpsuit, open collar |
| man 49 | HANDS_NECK | white suit, teal shirt |
| woman 37 | PRINTS, SKIRT_CLOTH, FLAG_TORSO | a dress with a peach and orange print (not listed; as seen) |
| woman 42 | PRINTS | yellow top with a daisy, blue pants, sandals: the belly is not skin |
| woman 48 | (the owner's rules only) | leopard print strapless dress, bracelets (keep colour) |
| head man 42 | KEEP | short spikes |
| head man 46, man 47 | GROW_SCALP | bald; bald with glasses |
| head man 48 | GROW_FACE | mohawk, shaved sides |
| head woman 0, 8, 17, 26 | KEEP | buns; forehead skin |

## The owner's rules for every outfit and head (2026-12-03 and 2026-12-04)

After the description rules, the script applies the owner's later rules to **every** outfit and head, not only the
described ones. Each is held by anatomy (the other outfits or heads in the same pose or turn) or by the cell's own skin
colours, never by colour alone. They are described in full in the VF1 document; in short:

- **Faces** (the owner: "Keep eyebrows lips and eye color normal. And eye whites."; and of a patchy face, it "reads
  like he has vitiligo"): brows, lashes, pupils, lips and irises are taken out of the skin (FEATURES); the pale skin
  around the eyes is added (EYE RING: lighter than 0.78, on the skin's hue, with chroma above 0.02, which eye whites
  do not have); every head grows into its own skin colours from all its turns inside the face envelope (GROW_FACE),
  highlights included; small untoned pieces enclosed by the face that touch no feature are filled (FACE HOLES).
  Woman 7 is the head the owner named: the pale skin around her eyes is now toned, and only her eye whites are not.
- **Bodies**: hands grow into wrists and arms, feet into legs (LIMBS, with FINGERS and the shading of the lit side;
  an outfit with bracelets or anklets in its description, woman 48, does not grow past them); small untoned pieces
  enclosed by skin on its hue are its shading (HOLES: man 12, "mustard hoodie, jeans", names no drawstrings, so the
  dots on his throat are the throat's shadow and take the tone); clothes are never toned and no torso is skin
  (CLOTHES); hands and feet are toned in every frame (HANDS AND FEET); and stray pixels are swept as in VV (SWEEP;
  pieces on a shoe under 4 px that do not touch skin are not feet).
- **The owner's check** ("Check all masks for problems, uncolored arms hands feet etc"): after everything, every
  cell is checked and what is found is counted and listed in `review list.txt`, unchanged.

## Steps and commands, in order

Run from the repository's root. `<WB>` is the workbench's `VF2` folder, `<IMAGES>` the vanilla game's `Images`
folder, and `<WORK>` an empty scratch folder outside the repository.

1. Keep the masks shipped before the change, for the previews:

       mkdir "<WORK>/before"
       cp patcher_assets/skin_masks/*.png "<WORK>/before/"

2. Fix the masks from the descriptions (writes `<WORK>/fixed/layers/<sheet>/Skin mask.png`, `changes.json` and
   `review list.txt`, and prints the counts below):

       python runtime/tools/skin_masks_from_descriptions.py --game VF2 --workbench "<WB>" --images "<IMAGES>" --out "<WORK>/fixed"

3. Build the shipped masks from the fixed copy with the patcher's own tool (soft 8-bit masks, eye whites and old
   heads; writes `patcher_assets/skin_masks/*.png` and `masks.json`):

       python runtime/tools/vf2_skin_masks_from_workbench.py --workbench "<WORK>/fixed" --write

4. Make the before/after pictures and run the containment check (it exits 1 if any check fails):

       python runtime/tools/skin_mask_previews.py --art-module src/vf2_skin_art.py --images "<IMAGES>" --before "<WORK>/before" --after patcher_assets/skin_masks --changes "<WORK>/fixed/changes.json" --out "<WORK>/previews"

5. Look at every `before and after` picture and difference map, then read `review list.txt`.

6. Run the patcher's skin tests:

       python -m pytest tests/test_skin_masks_from_workbench.py tests/test_skin_mask_rules.py tests/test_vf2_skin_tones.py tests/test_b200_skin_tones.py -q

## Outputs

- `patcher_assets/skin_masks/*.png` and `masks.json` (and the builder's `src/vf2_skin_masks.json` and
  `work/vf2_skin_masks.json`): the shipped masks. 13 sheets changed (bodies, actions, sit, highrez, heads and
  bigheads); `carrying` and the `Holiday` masks did not change.
- The 2026-12-04 run (`changes.json`) changed 8,238 cells and left 339 for review:
  - descriptions and clothes: 4,185 torso and 15,531 garment pixels no longer toned; 2,362 hand and 1,513 foot
    pixels toned; 326 soft edge pixels removed; cloth islands: 2,487 pixels in 140 cells no longer toned;
  - faces: 38,727 brow, lash and pupil pixels, 6,500 lip pixels and 10,534 iris pixels no longer toned; 46,709 eye
    ring, face and face-hole pixels toned;
  - arms and legs: 29,005 limb and 739 hole pixels toned; sweep: 570 specks removed, 2,015 added;
  - left after the run (all 0): torso, garment, hands, feet and features.
- The owner's check, listed in `review list.txt` and changed by nothing: 8,235 untoned skin-coloured body pixels
  touching the skin, 5,774 on faces (most are the edges of hair strands and brows) and 28 toned head pixels where
  the other heads are hair or background.
- Known leftovers, for the owner: man 36's khaki trousers keep a toned patch beside his swinging hand in two
  walking frames; woman 37's print stays toned on her sleeve and in a few skirt pieces that touch her hands; the
  `Holiday` masks are not covered by the descriptions and are shipped as they were.
