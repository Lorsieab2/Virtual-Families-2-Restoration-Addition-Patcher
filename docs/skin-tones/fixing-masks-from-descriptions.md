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
| `runtime/tools/vf2_skin_masks_from_workbench.py`, `runtime/tools/skin_mask_rules.py` | the patcher's own tool that builds the shipped masks from a workbench (soft 8-bit; eye whites and old heads; the skin's see-through outline, 2026-12-13) | yes |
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

The `Holiday` masks (four outfits a sex, 56 frames each: bodies 0-31, actions 32-46, sit 47-55, and a portrait) are
not in the descriptions; the owner's eye sweep (below) fixes them by the same anatomy, read from the stock outfits'
masks in the same pose.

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
| man 24 | KEEP, SHORT_SOCKS | mustard hooded jacket, olive shorts, white socks |
| man 3, 5, 36, 37, 41 | SHORT_SOCKS (with their sweep rules) | knee shorts, pale socks |
| man 34 | KEEP | white T-shirt, blue collar |
| man 38 | KEEP | white jumpsuit, open collar |
| man 49 | HANDS_NECK | white suit, teal shirt |
| woman 37 | PRINTS, SKIRT_CLOTH, HANDS_NECK, PANTS_CLOTH, BARE_LEGS | a long-sleeved knee dress with a peach and orange print, bare lower legs (not listed; as seen) |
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

## The owner's eye sweep (2026-12-04)

The owner: "Theres heads where the skin isnt totaly colored in esp close to the hairline / Why in the heck are the tan
clothes still colored?" Every row and frame of every sheet, the Holiday outfits included, was looked at in the
darkest tone. The script is the same file as VF1's (`tools/skin_masks_from_descriptions.py` there), and its section
"The owner's eye sweep" describes each rule: faces filled up to the hairline (GROW_FACE on every head, FACE EDGES,
again last once the faces are whole, empty turns seeded; above the middle of the face LIPS needs 36 degrees, so an
orange forehead shadow is skin and a pink brow is not); whole skin on heads (a part share of a head pixel let the game's light colour through VF2's
blend: every head pixel the mask has any share of is written whole); eye whites never toned (near-white, lightness
0.80 or more and chroma under 0.05, touching a pupil or an iris, or touching such a pixel); hair never skin (tan,
straw, blond and grey included); tan clothes (PANTS_CLOTH, UPPER_CLOTH, SHOES_CLOTH, with feet joining legs);
GARMENT; MIDRIFF. Old women's heads are not bound to their young faces in VF2 (OLD_FROM_YOUNG is VF1's only).

VF2 rows named by the sweep (RULES): SHOES_CLOTH for men 6 and 7; MIDRIFF for woman 21 (red crop top over a sash and
wrap skirt: the belly is toned, the sash and skirt are not).

**The Holiday outfits** (`holiday_outfits` in the script): each outfit's strip is read frame by frame against the
stock outfits' masks in the same pose (frames 0-31 against bodies00, 32-46 actions00, 47-55 sit00; the portrait
against that sex's column of highrez_bodies_final2); it only removes skin. TORSO as for the stock outfits; GARMENT:
a toned pixel of a colour the outfit leaves mostly untoned, not one of its own hand and neck colours; WHITE: a toned
grey or white pixel away from the anatomy hands and neck is cloth (VF skin is never colourless); the SWEEP of specks;
then ANCHOR: every Holiday outfit covers all but the hands and neck, so a toned piece is kept only if it reaches a
place where at least 85% of the stock outfits are skin (HOLIDAY_ANCHOR: the hands and neck; the women's bare shins
reach only about 70% where they sit, and WHITE spares the same 85% places); a piece reaching only 60% (a hand
where the stock women lie with bare legs) is kept when at least 80% of its pixels are the outfit's own sure skin
colours (HOLIDAY_OWN); or, for the pajamas' bare feet (HOLIDAY_BARE_FEET: woman 53
and man 53), the lowest 15% of the figure. Then PINK: a toned pixel pinker than VF skin (OKLab hue under 30
degrees, HOLIDAY_SKIN_H; skin is peach, 40 to 90) is cloth, and a toned piece left with fewer than 3 skin-coloured
pixels (hue 40 or more, chroma 0.06 or more) is what remains of a snowflake. BARE FEET: the pajamas' soles are
grey-pink and were never toned, so each foot grows from its toned skin through skin-hued or grey pixels in the lowest
30% of the figure (RAISED_FOOT), stopped by the red cloth and the green cuffs; a foot that shows only its sole (a grey
piece of 20 px or more, HOLIDAY_SOLE_MIN, touching a green cuff and the figure's edge) joins too. Snowflakes are at
most 13 px, sit inside the red and never touch a cuff. So the elf stockings' stripes, the pilgrim dress's grey
stockings and the pajamas' snowflakes are no longer toned, and hands, necks and bare feet (soles included) are.

**Other rows the coordinator's release check found (2026-12-05)**: woman 37's long sleeves had their print toned
beside the hands, so she is HANDS_NECK (only hands and neck on the upper body). SKIRT_CLOTH, which keeps her skirt's
print untoned, also took her shaded far leg below the knee-length dress (most other outfits wear trousers there), so
she is BARE_LEGS too: in the lowest 45% of the figure (LEG_BAND), an untoned pixel touching the toned leg and within
OKLab 0.035 of the leg's own colours joins it, until none does; the dress's dark hem is far from a leg's colour and
its print sits inside the dress. LONE SPECKS (every body sheet): a toned piece of at most 4 px
(LONE_SPECK_MAX) with no other toned pixel within 2 px is cloth when its colour is nearer the untoned pixels around it
than the cell's own skin (man 36's shorts hem above the sock); a lone bit of bare skin differs from the cloth around it
and stays. INNER_PRINTS (woman 37): a toned piece of at most 30 px that touches no background, where on average under
half of the other outfits are skin, is the print's (the peach tulips inside her skirt were toned beside her bare
legs). A WHOLE BARE HOLIDAY FOOT: a pajamas bare-foot piece that touches the background and holds enough skin to be a
sole is toned whole even when it is not the lowest one (the man's raised upper foot in frame 55 was untoned).

**The full audit (2026-12-06)**, besides the heads above:

- HAIR LEFTOVERS (after HAIR PAIR, both drawings): a curl's thin highlight that kept its hue in the young and the old
  drawing stayed a toned line through blond hair, and a lock's tips toned specks along a long fringe. A toned pixel
  with at least 4 of its 8 neighbors hair and at most 2 toned (a one-pixel line; a face's corner has 3) is hair, three
  times over from a line's ends in; then a toned piece apart from the cell's biggest one with at least half of the
  pixels around it hair is hair.
  `tests/test_skin_mask_rules.py::test_the_description_tools_hair_leftovers_take_a_curls_line_and_a_fringe_speck_but_never_the_face`.
- MIDRIFF (woman 21): the bare belly's middle is lighter and less colored than its shaded sides, so it stayed untoned.
  The belly now grows from the toned belly in the midriff band through pixels within OKLab 0.08 of the belly's own
  colors, on its hue and no richer than its richest pixel; the gold sash (another hue, richer) is never reached.
- SHORT_SOCKS (the owner: "the pale pink-white between the shorts and the shoes is SOCKS"; men 3, 5, 24, 36, 37 and
  41, the knee-shorts outfits, in every sheet and frame): the pale pixels (OKLab L at least 0.66, chroma at most 0.03)
  in the figure's lowest 40% are socks and are never toned, by any later step either. The shipped masks already left
  them out; a bent knee's warm skin between the shorts and the sock is not pale and keeps its own mask.
  `tests/test_skin_mask_rules.py::test_the_description_tools_short_socks_stay_cloth_and_a_bent_knee_keeps_its_mask`
  and, with `VF2_SKIN_WORKBENCH`, `test_the_shipped_vf2_masks_never_tone_the_knee_shorts_socks` (fails on any toned
  sock pixel in those rows).
- CLOTHING SPECKS (INNER_PRINTS on man 21, camo pants, and man 48, patterned sweater): camo spots by the boots and
  where he lies, and flecks on the sweater's sleeves, were toned. A toned piece of at most 30 px that touches no
  background, where under half of the other outfits are skin, is the cloth's (as for woman 37's tulips); his hands
  reach the figure's edge or are where nearly every other outfit's hands are, and stay. A piece reaching the figure's
  top 15% is the neck (seen from behind, inside the collar) and stays.
- HOLIDAY RAISED FOOT (the pyjamas, man 53's frames 8, 9 and 24): the back foot mid-stride sits above the lowest part
  of the figure, so ANCHOR took it out. In the pyjamas, a toned piece in the figure's lower half that reaches the
  background and is at least 60% peach skin is a bare foot. Snowflakes sit inside the red and are pink or white.
- HOLIDAY MIRROR (woman 50's portrait had one knee toned and the other not): a portrait stands facing us, so an
  untoned piece lying where a kept piece on the other side mirrors (at least half of it, within 3 px) is kept when it
  is the outfit's own skin color (80% of its pixels within OKLab 0.035 of the sure pieces' colors).
- The held white mug (man 53's frame 48) and the halos around bare hands, feet and ankles were checked on the
  current masks: the mug is not toned, and the light ring is gone (the hands and feet rules above). A ring rule was
  tried and left out, because it toned the edges of sleeves.
- LONG_SOCKS (VF1's men 4 and 5; the owner: "Yellow-shirt is wearing long socks with a thin skin strip between it
  and the shorts"): the rule is in the shared script; no VF2 outfit wears long socks to a strip (the knee-shorts socks
  reach the shorts), so no VF2 row uses it. The strip it tones is never taken out again by the last consistency
  round.

STRICT HAIR (RULES `strict_hair`, women 25, 38, 41, 43 and men 25, 38, 39, 43, 45; the release check): their tan,
golden and blond hair was toned beside the cheeks and ears, where the other heads are skin, so the hair tests (only
where under 12% of the others are skin) never looked there, and it is the same color as their face highlights, so
color cannot part them. Their faces are drawn to the same outline as every other head, so after the eye whites a
toned pixel where under 30% of the other heads (same turn) are skin is hair (STRICT_HAIR_SHARE). Big heads are drawn
to their own outlines, so there only such a pixel nearer the head's own hair than its face is taken out.

UP TO THE HAIRLINE (HAIRLINE; the owner, 2026-12-06, every head in VF1 and VF2: "its better to go up to the hairline
and paint instead of trying to avoid it."): after STRICT HAIR, the finished face reaches 2 px further into the edge of
light hair (FACE EDGES without the comparison with the hair: a pixel or two of the hair's edge toned is better than an
untoned pale band at the forehead, temples, sideburns, ears, nape or a scalp under thin hair). It grows only from the
face (toned pieces of 40 px or more, never a stray speck in the hair), never inside the face, never within 2 px of an
eye, a brow or the lips, never into dark hair (more than 0.30 darker than the skin) and never further than OKLab 0.2
from the skin (an earring, a hat).

EYE WHITES, LAST OF ALL (after the hairline, repeated until nothing more is taken). A pale cheek highlight beside an
eye is skin, not an eye white (Codex on the release check; the patcher's own eye-white rule,
`skin_mask_rules.pale_skin`): a near-white pixel on the skin's own path (its hue, more chroma than 0.02, at least the
skin's median lightness; the path measured on the cell's skin that is not near-white) is left toned when it is
outside its eye's box (the bounding box of a pupil or iris and the true white, chroma under 0.02, touching it). Inside
the box it stays an eye white: the whites are cream at their corners and edges (lightness about 0.99, chroma 0.03 to
0.05, on the skin's hue). The eyes are found from the anatomy: a pupil or iris piece is an eye's only when under half
of the pixels around it are skin (an eye's pupil sits in its iris, white and lashes), so the near-white highlight
beside a nostril, a mouth corner or a freckle (dark pieces that sit in the skin) is skin (the owner: only eyes, brows,
lips and hair stay untoned). Each round looks at the skin both as it is and as the patcher's rules will leave it.
`tests/test_skin_mask_rules.py::test_the_description_tools_eye_whites_leave_a_pale_cheek_under_an_eye_toned` and
`::test_the_description_tools_eye_whites_leave_a_highlight_by_a_nostril_or_a_freckle_toned`.

GRAY EYES (2026-12-06, VF2 women 35 and 36, front views: the owner's rule that eyes keep their own color). Some eyes
have gray whites and a gray or brown iris that was toned, so the pupil's ring looked like skin. Such a pupil is still
found from the anatomy, against the lit face around it: it is a gray eye when it is round (at most 4 px each way; a
strand of hair over the forehead is long), at least 3 pixels within 3 px are a white with no hue (lightness 0.8 or
more, chroma under 0.02; a hair strand by a pale forehead has none) in a white of at least 8 pixels (a glint on a
pair of glasses is not), and under half of the pixels around it are skin as light as the face (the 75th percentile of
the lightness of the skin within 6 px, less 0.1). Those darker pixels within 2 px of the pupil that are no more
colorful than that skin (1.25 times its median chroma; hair is more) are the gray iris and stay untoned, and the
white is every near-white pixel or gray one (lightness 0.7 or more with no hue: chroma under 0.02, so never a pale
cheek on the skin's path) joined to the eye within 6 px. Every other eye (found as before) also keeps the gray,
hueless part of its white (darker than the lit face; a hueless shine on the bridge of the nose or a pale jewel is
lighter and stays toned) within 6 px of its pupil and the untoned iris around it (a three-quarter view's gray white
lies past its brown iris); a cream pixel there is left to the rules above (a cream scalp by a dark crest of hair is
skin). The lightness threshold is not lowered anywhere else. The same gray eyes turned up on other VF2 and VF1 heads
(gray-white sockets around brown irises), and they are untoned too.
`tests/test_skin_mask_rules.py::test_the_description_tools_eye_whites_find_a_gray_white_eye_with_a_gray_iris`.

BIG HEADS: FOREHEAD, SHADE AND BLENDED EDGES (FACE FILL; the owner, 2026-12-06, VF2 big heads and VF1's: "why does
the bigheads vf portrait look splotchy and inconsistently colored at the forehead and cheeks"). After the hairline,
on the big heads only. FILL: from the face, as far as it reaches, every opaque pixel of the face's own colors (within
OKLab 0.05 of its inner skin, with chroma, no more than 0.30 darker than the skin) that the face, its features and
gray or black hair enclose: the cream forehead and eyelids under dark bangs, which the workbench left out (a large
untoned patch is not reached by FACE EDGES, which takes it for hair). Never under blond, brown or red hair, whose
colors can be the face's own. BLEND: then one ring of the pixels that blend the skin with a darker core (a brow, a
lash, dark hair): at least 0.1 darker than the skin and no more than 0.5, beside a core at least 0.1 darker again,
gray or on the skin's hue and no richer than 1.5 times its chroma (orange or red hair never); and one ring of the
face's soft outline (alpha under 128). Before this, those pixels kept the game's own light skin, a thin bright line
along every brow, lash line, hairline and the face's outline on the darker tones. Eye whites, irises, lips, the pale
gray beside an eye and the cores of the brows, lashes and pupils stay untoned; VF1's old women keep to the young
face. The final features check counts these blend pixels on their own ("big-head blend pixels toned on purpose")
and still fails on any other toned brow, lash, pupil, lip or iris pixel.
`tests/test_skin_mask_rules.py::test_the_description_tools_face_fill_tones_a_forehead_under_bangs_and_a_brows_blended_edge`.
HAIR PAIR (the full audit, 2026-12-06: whole long hair, bangs and curls toned on the big heads, blond and light
brown hair as light as the skin). Every head sheet has a young drawing (00) and an old one (10) that are the same
drawing, outline for outline, and the old head's hair is gray. A pixel opaque in both that has no hue in one (chroma
under 0.035) and a color in the other (at least twice that) is hair that grayed, whatever its color, in pieces of at
least 6 pixels; it is taken out of both drawings. Skin keeps its hue in both, and the eyes, teeth and glasses are
alike in both. A man's old head also grows a gray beard and stubble, so on a man only the top 55% of the head
counts. The pair is used only where the outlines overlap at least 95%.
`tests/test_skin_mask_rules.py::test_the_description_tools_hair_pair_finds_blond_hair_that_greys_and_never_the_face_or_a_beard`.

EARS (big heads; the full audit, 2026-12-06: cream ears on the big heads). An untoned piece of skin color (within
OKLab 0.2 of the inner skin, no more than 0.30 darker, on the skin's hue and no richer than 1.5 times its chroma) of
at most 80 pixels that touches the face, has at least 70% of the pixels around it the face or the background, sits
in the top 75% of the face (a strand under the chin never) and holds no hair (HAIR PAIR) and no eye, brow or lip is
an ear and is skin. `tests/test_skin_mask_rules.py::test_the_description_tools_ears_tone_an_ear_beside_the_face_but_never_hair`.

FOREHEAD AND HAIRLINE (every head sheet; the owner, 2026-12-07: "beware of light patches in the hairline" and "fix
the light pixels in the hairlines", male head 32's pale forehead above his glasses, big head row 1's light patch
under the bangs, and the Family Tree's Bonzo, Zodiac and Papiri). `forehead_and_hairline`, after EARS, adds two
kinds of pixels to a head's skin, never an eye, brow, lip, iris or eye white (`head_features`, `eye_whites`):
FOREHEAD: an untoned pixel that keeps its hue and lightness in the head's old drawing (so it is not hair, which
grays; HAIR PAIR's 95% overlap rule), is within 2 times the hue reach and OKLab 0.2 of the inner skin and no darker
than the features' line, reached from the face across at most 6 pixels (a glasses frame or a bridge strip between);
a jump crosses only what both drawings share, never hair (a pixel more than FH_WALL_DE 0.06 OKLab from itself in
the other drawing) thicker than a two-pixel strand, so a hair flower above the bangs (big head row 18's yellow
blossom, the same in both drawings) is never reached.
BLEND: up to two rings around the skin of pixels that lie between a skin pixel and a darker pixel (hair, a frame)
within 2 pixels, at least 30% of the way toward the skin: a hairline's mixed pixels, toned for their skin share (the
mask is 1-bit; alpha is never changed). A blend is told from hair texture by the old (or young) drawing: it grows
only from skin that keeps its hue in both drawings, and the same pixel there must be the same mix of the same two
pixels (a strand of hair turns into the other drawing's gray or lavender hair). The forehead is only above the
eyes (an earring keeps its colour in both drawings too), and a light highlight or cream speck the same in both
drawings and mostly ringed by the face is skin however light. Any pixel whose toning would make the final features check find a new
feature is taken back with its neighbors. The report counts "forehead pixels toned up to the hair" and "mixed
hairline pixels toned".
`tests/test_skin_face_features_hairline.py` pins the heads (no light patch on Ebony, the features' contrast on
Porcelain and Ebony) and draws the rule on a synthetic head.

The recolour keeps the features clear the Virtual Villagers patcher's way (`src/vf2_skin_art.py` `scales` and
`toned_light`, the DLL's `Scales` and `ToneLight`, number for number with VV's `shade()`): below the middle skin
every tone keeps the art's whole shading (SHADOW_SHADING 1.0) down to SHADOW_FLOOR (0.06), squeezed only where a dark
tone has less room, and a light tone whose lit side the ceiling stops shades deeper by FEATURE_GIVE (0.6) of what it
lost. The middle skin and the lit side are as before (SHADING 0.65), and the chroma floor follows the darker shadows.
A gray or white hairline's mixed pixels (lighter hair, no hue) are BLEND pixels too.

BROWS AND HAIR, LAST (every head sheet; the owner's rule, relayed 2026-12-08: inside a face only the eyes, brows, lips
and hair stay untoned, so brows and hair are never skin). After FOREHEAD AND HAIRLINE, `brows` takes out of each head's
skin, even where the paired drawing matches: (1) a brow arc, in the band above each eye (as tall as the eye, at least
BROW_ZONE_MIN 3 px, the eye's columns and BROW_SIDE 2 px either side): a piece of at least BROW_PIECE 15 px, any hue,
BROW_C 1.4 times the skin's median chroma or more and not more than BROW_DL 0.15 darker than the skin, grown into its
rims at BROW_EDGE_C 1.1 (row 1's woman and Zodiac: orange arcs; row 41's men: blond); (2) a grayed brow, a pixel in
that band that the other drawing shows darker and no longer on the skin's hue (male head 32 old). Zodiac's eyelid
crease, under the brow band, stays skin. Then HAIR LAST: a toned pixel colourful in both drawings (HAIR_LAST_C 0.07)
whose hue turns between them by more than PAIR_HUE 45 degrees is hair (HAIR PAIR now also counts a hue turn: the big
heads' old hair is lavender, not gray), so the blond and orange bangs of big head rows 26, 37, 38 and 41 to 45 stay
untoned. The cream line under the old man 32's silver hair is hair-gray (chroma under GROW_MIN_C) and stays untoned.
With them, the Virtual Villagers patcher's brow band (row_band; VV #965, 6d3180115,
scripts/skin_gate_brows_2026_12_08.py, rule for rule): the toned pixels 6 to 2 rows over each eye white's top row,
across its columns and 2 more either side, that are 0.15 or more darker than the cell's median skin, or 0.05 darker and
either grayer (chroma under half the skin's) or 25 degrees or more off its hue, are brows; a piece of them touching the
eye's whole white (grown through the light, hueless untoned pixels joined to it: L 0.75, chroma under 0.06) is the lash
line and stays toned, and a pixel FOREHEAD took (a half-light hairline pixel) stays toned too: the forehead wins.
The report counts "brow pixels no longer toned" and "hair whose hue turns, no longer toned (last)". Pinned in
`tests/test_skin_face_features_hairline.py` (brows, bangs, the crease, the cream line).

BLEND and SPECKS never take a colourful pixel off the skin's hue (chroma GROW_MIN_C or more, more than OFF_HUE, 3 times
GROW_HUE, from it) that both drawings share: a hair clip's green leaf (big head 10 row 16), green irises (female head
10 row 42) and an earring's eye ring (big head row 37) once came in as blends or specks. Such a pixel blends only
with hair that the other drawing changes (red hair going gray at male head 32's hairline stays a blend).

HAIR OUTLINE (every head sheet; the VF chat, 2026-12-08: black streaks on Jessiana's Ebony forehead under her bangs).
After BROWS AND HAIR LAST, `hair_outline` takes out of each head's skin, two rings deep, the toned pixels above the
eyes more than FEATURE_DARK 0.3 and HAIR_OUTLINE_DL 0.05 darker than the skin's median (a hairline BLEND is not) that touch an opaque untoned pixel (the hair, a brow),
never within 1 px of an eye white or iris (the lash line stays skin): a strand's dark outline is the hair's, and the
shading took it to black on the dark tones. Untoned it keeps the game's dark brown. The last pass takes what is left
of it with the eye whites. The report counts "dark
hair-outline pixels over the forehead no longer toned".

EYE WHITES reach the whole white (Logino, big head row 36: the lower half of his whites, past the iris's reach, was
toned and went dark on Ebony): `eye_whites` now also takes every true white (near-white, chroma under PATH_WHITE_C)
joined to the eye's white within EYE_WHITE_REACH 12 px of the pupil or iris. The last pass, as before, untones every eye white.

The brow band, HAIR SHADOW and THE CROWN find the eyes with `main_eyes`: of the eye-white pieces, those at least
EYES_SHARE 0.25 the size of the biggest whose top row is within EYES_ROWS 8 of its top. VF2's own guard: a gray head's
silver highlight high on the scalp (big head 10 row 34, the receding old man) passed for an eye white, and the brow band
then untoned a strip of his scalp. VV's heads draw no such highlight.

HAIR SHADOW, THE CROWN and FACE LINES (every head sheet; the Virtual Villagers patcher's release-gate scalp and
crow's-feet passes, VV #965 a9c6207c7, scripts/skin_gate_scalp_2026_12_08.py and skin_gate_face_lines_2026_12_08.py).
After HAIR OUTLINE: `hair_shadow` takes out a toned pixel over the eyes' top row SHADOW 0.20 or more darker than the
face (the mark from the eyes' top row to 8 rows under their bottom), or down to their bottom row (the temples)
SHADOW_EYES 0.30 darker, joined to the hair (untoned opaque pixels) directly or through other such pixels: the hair's
shadow and the gaps between strands, which toned went to the floor and read black on Ebony. Never within SHADOW_GUARD
3 px of an eye white, and (VF2's own guard) never in the SHADOW_BROW 8 rows over one across its columns and 3 more:
VF2's big heads draw their brows there, and the brows are untoned, so VV's rule read a brow as hair and took the toned
pixels round it. `scalp_crown` (only the heads in CROWNS, each looked at: big head 10 row 25 column 3, the cream
forehead inside her gray hair above her glasses) tones an untoned opaque piece of SCALP_MIN 6 or more pixels, SCALP_ROOM
4 or more rows over the eyes, SCALP_L 0.70 light, chroma 0.04 to 0.16, hue 50 to 100 degrees, whole. A pale streak on
hair is shine and no crown; on every other head the same test finds blond and tan hair, so it is never run there.
`face_lines` tones a yellow-green piece (hue 95 to 140, chroma 0.09 or more, L 0.65 to 0.93) of at most LINE_MAX 4
pixels from the eyes' top row to LINE_BELOW 4 rows under their bottom, with LINE_NEAR 3 toned pixels round one of its
pixels and none beside an eye white, when nothing but skin, the eye's whites and the see-through edge surround it: a
wrinkle line drawn on the skin. The report counts "hair-shadow pixels over the eyes no longer toned", "pale crown
pixels toned" and "face-line pixels toned".

VF2's own rule on top of VV's hair shadow (the coordinator, 2026-12-08: Logino's bangs showed tan specks on Ebony): a
pixel leaves the mask only if its art color is nearer (OKLab) the head's hair color (the middle of its untoned opaque
pixels over the eyes) than its skin color (the middle of the face).

LIT SKIN UNDER A BROW (`lid_light`; the coordinator, 2026-12-08: Jessiana's pale yellow-orange arc under her brow
stayed untoned and showed as a big light patch on the dark tones). Of the brow ARC's pieces, one with the brow's dark
stroke over it (a pixel LID_DARK 0.15 or more darker than the skin within LID_ABOVE 4 rows over its top pixel, in at
least LID_SHARE half of its columns), of at most LID_MOST 80 pixels and a mean chroma under LID_C 1.65 times the
skin's, is the lid or brow bone lit: skin, toned (never an eye, lash or lip). Only the dark stroke stays untoned. The
orange and blond bangs over the brows (big heads rows 37 to 44) are bigger and richer (1.7 to 2.3 times, 90 to 430
pixels) and stay hair. The report counts "lit lid pixels under a brow toned".

NO LIGHT SPECKS (the owner's standing rule, no light hairline pixels). Every pixel the brow band, the hair outline or
the hair shadow takes out is lighter in the art (L 0.40 to 0.68 on Logino) than the darkest tones' skin (Ebony about
0.27), so untoned it is a light pixel on them. Last of the head passes, one left sitting in the skin (SPECK_BACK 4 or
more of its 8 neighbours toned, SPECK_ROUNDS 3 rounds), lighter in the art than SPECK_L 0.35 (a brow's dark stroke never
is), down to the eyes' bottom row and never an eye white or iris, is toned
again, as before those passes; a brow's or a strand's own pixels, among their own, stay out. These are toned on
purpose and counted with FACE FILL's ring. The report counts "light specks at the hairline and brows toned again". Two more ways back, by the coordinator's rule (a pixel leaves the mask only if its color is nearer the hair's than the
skin's, and is not a brow): a taken light pixel nearer the skin's color (`nearer_skin`), never a feature, is toned
again; and, by eye on Logino's Ebony bangs, a taken light pixel over the eyes' top row away from the eyes and brows
(`eye_guard`: the eyes grown SHADOW_GUARD and the SHADOW_BROW rows over them; never a brow or the brow band) is the
hair's lit tip at the bangs and stays toned as on main, since untoned it reads as a tan dot.
THE SWEEP of every head (the coordinator, 2026-12-08; the owner wants these fixed in all games), measured on Ebony:
- a light forehead or hairline left untoned under light hair (`light_forehead`): an untoned opaque pixel over the
  eyes' top row, on the face's hue (SWEEP_HUE 25 degrees), within SWEEP_L 0.08 of its lightness, the same color in
  the head's other drawing (FH_SPECK_DE; hair changes with age, skin does not), with SPECK_BACK 4 or more toned
  neighbours, never a feature, brow arc or eye white, is toned;
- light hair toned as skin (a dark patch in light hair): looked for on every head and none found; the candidates (a
  toned pixel over the eyes that changes color with age and is grayer and lighter than the face) were the skin's own
  edge at a part, so nothing is taken;
- eye whites toned (black beads): `eye_whites` is run on the final mask and every white it finds is untoned last;
  irises are held by the "left after (must be 0)" check.  Step 3 (`skin_mask_rules.apply_rules`) runs it once more on
  what its own rules leave, since taking skin away can bare a white beside it.
The report counts "light forehead and hairline pixels toned (sweep)" and "eye-white and iris pixels no longer toned
(sweep)".

THE LIPS (the recolour, not the mask; the owner, 2026-12-07: "Make sure the lips in porcelain are visible like the base
skin tone!!! Across all skin tones!!!"). The Virtual Villagers patcher's `lip_pixels` / `lip_piece` / `_lip_steps` as
of its 2026-12-08 update (VV branch fix/skin-gate-103, 2f2e30d65; `src/vf2_skin_art.py`, the DLL's `ToneLips` /
`LipPiece`, rule for rule): on a head sheet a lip is an unmasked, opaque pixel of OKLCh hue 330 to 49 degrees and
chroma 0.06 or more, over the chin (skin below it in its column) and inside the face (skin left and right in its row),
or on the face's edge within LIP_EDGE 2 px in a head with none inside. A warm one (hue past 45) must stand off its
cheek. An 8-connected piece of them is the lips when it reaches below 0.55 of the head's height (or, the lowest piece,
below LIP_HIGH 0.3: a face looking up), unless it sits over an eye's white (a brow), runs on into red covering more
than LIP_SHARE 0.15 of the head (hair), or lies by an eye's white at least 3 rows tall: beside it without reaching
below it (its outline), within 1 row under it (a glasses rim, a lower lid), not below its top, or farther than
LIP_REACH 0.5 of the face's widest row past the eyes. A small mouth drawn inside the mask (at most LIP_PULL 3 px,
red, darker and more colourful than its cheek, between the eyes' outer whites, in the lower face) is pulled out of
it. Each piece takes one lightness step (`lip_piece`): its middle pixel walks the steps, every pixel keeping its own
hue, chroma and offset from it, to the first step at which the piece's mean distance from the toned cheek round it
(the mask within 2 px, lips not counted) reaches the art's and LIP_MARGIN 3% more, else the farthest. On a light tone
(toned cheek L 0.6 or more) the steps go darker first (16 down to SHADOW_FLOOR), then lighter; on a darker tone
lighter first (at least the art's lip-to-cheek gap and LIP_LIFT 0.05 over the toned cheek), then darker. This ends
the speckle of light and dark single pixels on big head row 42's woman.
Of what is left the biggest group (LIP_NEAR 3: lips more than 3 px apart are not one mouth; then the lowest, then the
first) is the mouth, one mouth a head.
VF2's own guard, kept because VV's rules miss two VF2 cases (and applied before LIP_NEAR): LIP_CROWN 0.3, a piece whose red (diagonals too, within
the head's columns) runs up above 0.3 of the head's height is not lips. VV's eye rules look for an eye's white; VF2's
red glasses frames hold blue lenses (big heads rows 9, 17, 21 and 32: the lower rims came out as lips), and VF2's
small heads look up and to the side with red or auburn hair at the brow (female heads 17, 22, 30; male heads 9, 21,
30, 34).
`tests/test_skin_mask_eye_whites.py` fails if any eye white of a head sheet is toned (it needs `VF2_SKIN_WORKBENCH`).

THE FOREHEAD BETWEEN THE BANGS (the coordinator and the VF chat, 2026-12-09; `forehead_gaps`, `brow_arcs`). On Ebony
the light-haired big heads (bigheads10 rows 37, 42, 45 and 47) showed peach forehead between their bang strands and
under the bang edge, the old mohawk man (male_heads10 row 48) a pale scalp highlight, and some side and back house
views a 1-3 px light rim at the hairline. Over the eyes' top row, an untoned opaque pixel lighter than SPECK_L that is
no eye, lash or lip (`head_features`), no eye white and no brow arc is forehead skin and toned when it is:
* the same colour in the head's other drawing (hair changes there), nearer the face's skin than its hair, on the
  skin's hue (GAP_HUE 30 degrees) or a pale lit gray (under GAP_GRAY chroma), and no brow; or
* skin by its own colour, whatever the other drawing has: on the skin's hue, at least GAP_MIN_C 0.6 of the face's
  middle chroma and at most GAP_RICH 1.2 of its 98th percentile, and within the face's lightness (its 10th
  percentile up to its lightest plus GAP_LIT 0.05: lit highlights are skin); or
* a pale cream or peach highlight under that chroma (GAP_CREAM_C 0.008 or more), within GAP_PALE_HUE 12 degrees of
  the skin's hue, in the face's lightness, nearer the skin than the hair and no brow. Whiter has no hue and stays
  hair, and old man 32's cream line under his silver hair (13 to 30 degrees off) stays hair-gray.
A piece of them is toned when it touches the toned skin, or, cut off from it between two strands, when its pixels on
the skin's hue (a gray headband is none: big head 0 row 30's Zodiac) number GAP_PIECE 3 or more within GAP_ABOVE 0.25
of the cell's height over the eyes and the face's columns (GAP_SIDE 3 more). Hair richly coloured in both drawings
whose hue turns (`hair_pair`, HAIR_LAST_C) is never one of them. A piece
the other drawing does not keep that is bigger than GAP_MAX 0.5% of the cell keeps only its kept pixels (a blonde
fringe is never forehead). Lavender, gray and white hair stay hair by colour.
A brow arc is the thin drawn line over each eye: in each column over the eye (ARC_ROWS of the cell's height, the eye's
columns and ARC_SIDE 2 more) the most colourful untoned pixel at ARC_C 1.25 of the face's middle chroma or more and
ARC_DARK 0.1 darker than its middle lightness, plus its richer neighbour (ARC_THICK 2 px), and of those the biggest
piece, one arc an eye, never across the bridge. A light peach band as light as the face (the bangs' warm shadow) is
no brow and is toned. The arcs stay untoned on every tone.
The eye finder takes a white piece as an eye only when at least EYES_RING 30% of the ring EYES_RING_GROW 2 px round it
is toned skin (a hair highlight is ringed by hair); when no piece is so ringed (eyes behind glasses, ringed by the frame
and the lens) the pieces are judged as before. Forehead pixels are never eye whites (`eye_whites` on the skin with them
is left out), and step 3 (`skin_mask_rules.apply_rules`) tones again what rule 2 or the last eye sweep took back of
them, never hair that greys or turns between the drawings (`hair_pair`).
`tests/test_skin_face_features_hairline.py::test_the_forehead_between_the_bangs_is_toned_and_the_brow_arcs_are_not`
pins rows 37, 42, 45 and 47 and the mohawk man: nothing `forehead_gaps` finds is left untoned, and no brow arc (found
against the workbench's hand-drawn mask) is toned.

FOREHEAD LIGHT (the owner, 2026-12-10: "fix the light pixels on the foreheads. the eye whites are already correct so
the rest of the light pixels are skin"; the Virtual Villagers patcher's same fix: single cream or white dots at the
hairline and between the brows of the big heads, very visible on Ebony). `forehead_light`, run in step 3
(`skin_mask_rules.apply_rules`, after the eye sweep and the forehead between the bangs, until it finds nothing more,
and before only the reviewed eye list below),
tones whole the untoned pixels of a head cell that are, from the anatomy:
* over the eyes' top row by more than LIGHT_EYE_ROWS 2 rows (the forehead, the hairline and its gaps, between the
  brows), and never within 3 px of an eye's whole area (its white, iris, pupil and lashes: every untoned pixel joined
  to the eyes in their rows), so the eye-white mark is exactly as it was;
* light (LIGHT_L 0.6 or more), on the skin's hue (GAP_HUE) and no richer than the face, or cream or white (chroma
  under EYE_WHITE_MAX_C);
* not hair: the same colour in the head's other drawing, or light skin or white there too (hair darkens, grays or
  turns lavender with age; a gray brow is dark in the young drawing), nearer the face's skin than its hair, never hair
  that grays or turns (`hair_pair`), a brow (`brows`, `brow_arcs`), an eye, lash or lip (`head_features`) or an eye
  white (`eye_whites`, before and after), and never touching a hueless light mass of more than LIGHT_GRAY_MASS 24
  pixels (gray or white hair, a silver headband);
* a spot in the skin: a piece of at most LIGHT_PIECE 12 pixels touching the face's own skin (its biggest toned piece,
  never a stray toned bit in the hair).
A piece whose colour is not clearly the skin's (LIGHT_HAIR: 0.6 times nearer the face's middle colour than the hair's)
is unsure, and so is a piece holding a neutral mid gray (chroma under LIGHT_GRAY_C 0.01 and lightness under
LIGHT_WHITE 0.8: gray hair, a gray beard or a glasses frame on the small heads; the skin's own white rim is warmer or
whiter): blond and light hair tips are as light as the forehead, so it stays untoned and is listed for the owner.
Two cells were looked at by eye and their only light pixel is a glasses frame (LIGHT_NOT_SKIN), so they are skipped.
The nose bridge at the eyes' own rows is not touched: there the light pixels are the whites' cream inner corners.
`tests/test_skin_face_features_hairline.py` and `tests/test_skin_forehead_light.py` pin it: no head cell keeps a light
forehead pixel that the rule finds, no eye white is toned, and seven cells' dots (the white rim along big head row 5's
purple bangs, the cream tips between row 7's blue bangs, the mohawk man's scalp and single dots at the hairline) are
toned.

BOTH EYES ALIKE (the owner, 2026-12-10: "fix this guy's eyes. the right one should be like the left. same for all
heads", then "i mean the right eye is not a neat circle like the left one. and the smeared eye too."; VF too). On a dark
tone one eye of many heads showed a chipped white (stock eye-white pixels toned into the skin) or a light smear beside
it that the other eye has as skin. `runtime/tools/skin_eyes_reviewed_2026_12_10.json` is the explicit, reviewed list:
per head cell, the pixels (row:column in the cell) put back as eye white ("untone": stock gray-white, light and nearly
hueless, inside the other eye's white mirrored) and the light smear pixels toned as skin ("tone"). `apply_rules` applies
it after everything else in step 3, so a regeneration keeps it. The proposals came from a mirror rule (frontal faces:
the two irises paired at one height, each eye's white compared with the other's mirrored; never the iris, pupil, brow,
lashes or lid line, never above the iris top, never 3/4 views), and every cell was looked at on Ebony before and
after; the cells rejected by eye (3/4 views, blocky bars, hair, glasses, a white on one side only) are not listed.
Untoning only ever puts back a stock eye-white pixel, so a real eye-white edge is never taken into the skin.
The audits record the listed toned pixels apart (`eyes alike (owner)`, `eyes_owner`), never as eye whites or odd hues.
`tests/test_skin_eyes_alike.py` pins the list's counts, checks the shipped masks follow it, and pins four faces whose
eyes now match better (male_heads00 r7c5 and r13c5, bigheads00 r13c1, bigheads10 r43c1).

FACE SPOTS (the owner, 2026-12-11, word for word: "Make sure all light spots are covered on the face!!!", "Look at the
hair color first and note its shape." and "use learning to paint the right pixels!!!"). On a toned head every light
face pixel is skin; only the eye whites and irises, the pupils, the brows and lashes, the lips, and real hair (and
glasses or ornaments) stay the game's own color. `runtime/tools/skin_face_spots_propose.py` proposes them, the same way
as the Virtual Families 1 patcher: the hair first (its mass outside the face's hull, its kind from its median color,
its shape grown into the face through its palette), then the guards (the whole eye, pink or red lips, the brows), then
the candidates (untoned light pixels in the face joined to the skin) in three strict places only: enclosed in the skin,
a warm dot on the face's outline below the eyes, or a warm strip at the temple beside dark hair. A gradient-boosted
classifier (`runtime/tools/skin_pixel_classifier.py`; skin, hair, eye, lip, line), trained on the labels we trust,
vetoes any it reads as hair, eye or lip. Held out (head rows 0, 3, 6, ...; 249,651 labeled pixels) it is right on
92.7% of them. Two features are left out: the distance to the marked skin and "in the hair's shape" give away a
pixel's own label. The 1,409 proposed pixels in 755 cells were each looked at, 6x, as the art beside Ebony after and
the marks; a cell with any doubtful pixel was rejected whole: 633 cells (1,281 pixels; mostly eyes, brows and light
hair edges). The list `FACE_SPOTS` (`runtime/tools/skin_face_spots_list.py`) keeps 122 cells, 128 pixels (male heads
52 young and 42 old, female heads 8 and 11, big heads 3 and 12), and `apply_rules` tones them after the forehead light
pass, before BOTH EYES ALIKE. Tests: `tests/test_skin_face_spots.py`.

BLOND DREADLOCKS (the owner, 2026-12-30): man 44 (blond dreadlocks, `male_heads00` and `bigheads00` row 44) had
his dreadlocks toned, half the hair in the side views. Man 12 is the same drawing with brown hair and man 44 old
(`male_heads10`) the same with gray, so hair is what is dark brown on 12 and gray on the old 44; those pixels,
and pieces that touch no skin of man 12's mask, are out of the mask. Edited in the shipped masks: a new mask from
the workbench must leave them out too.

## The skin's see-through outline (2026-12-13)

The owner's rule: every light skin pixel gets toned, except eyes, brows, lips and hair. On Virtual Families 1 the main
PC found the faint outline pixels of an arm left untoned (light dots round the arm on a dark tone); VF2's masks had the
same gap: the owner's paint stops short of many faint skin-coloured edge pixels.

`outline_skin`, last of all in `runtime/tools/vf2_skin_masks_from_workbench.py` (after `apply_rules`), on every mask,
the Holiday outfits' too (Virtual Families 1's rule, number for number): a pixel the art draws part see-through
(alpha 1 to 254) that touches the skin in its cell is skin when its colour is the skin's: on the hue of the cell's
opaque skin (within 40 degrees, chroma 0.02 or more), no darker than that skin's 2nd percentile less 0.05 (the
recolour's reach: the dark drawn outline stays as it is), and nearer (OKLab) to an opaque skin pixel within 3 pixels
than to any other opaque pixel there (cloth, hair, an eye, the lips). On a head sheet an eye's near-white (L 0.80 or
more, chroma under 0.05), the lips' red to pink (hue 330 to 49 degrees, chroma 0.06 or more), a brow's dark (0.25
under the cell's skin middle) and a stock eye-white pixel BOTH EYES ALIKE put back never are. It runs again until no
such pixel is left, and it only adds pixels. Tests: `tests/test_skin_mask_outline.py`.

The outline must not change the colour of the rest of the skin (the VF main PC, 2026-12-13). VF2's masks already
held many faint painted pixels, so leaving out every pixel under alpha 128 (Virtual Families 1's rule) would have
moved the bodies too. So every mask is now an 8-bit grey picture, and an outline pixel is 254 (`MASK_OUTLINE`): toned
wholly (its share is 255, as the art draws it part see-through), but never counted in its person's percentiles, middle
or frame sizes (`src/vf2_skin_art.py` `Band.counted`, `runtime/native/b200skin/b200skin.cpp` `Counted`, `SkinOutline`
in `skin_tables.h`). On a head sheet the lips are found, and their cheek taken, as on a mask without the outline (an
outline pixel is not skin to them: `Band._toned_lips`, b200skin.cpp `ToneLips`; counted as skin there, it took 4 lip
pixels of female_heads10 row 26 and moved others). Every other skin pixel is 255 (the paint was the art's own alpha, so its share was 255 already;
the 235 painted pixels of alpha 254 would otherwise read as the outline). The DLL and `vf2_skin_art` still read a
1-bit mask by its PNG bit depth, and it holds no outline.

On the workbench of 2026-12-13 it adds 84,308 outline pixels to the 2,111,038 skin pixels of the 30 masks (none
removed): female bodies 23,872, female actions 15,520, male bodies 11,326, female sitting 7,410, male actions 6,583,
male heads 3,807 and 2,090, male sitting 3,629, female heads 2,540 and 1,338, the portrait bodies
(highrez_bodies_final2) 2,641, big heads 320 and 70, the Holiday outfits 3,162 (3 to 869 a mask), carrying.png none.
The 30 masks went from 1,113,386 to 738,962 bytes (female_bodies00.png, the largest, 328,822 to 172,018): every
painted pixel is 255 now, which packs better than the alpha it held.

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

       python -m pytest tests/test_skin_masks_from_workbench.py tests/test_skin_mask_rules.py tests/test_vf2_skin_tones.py tests/test_b200_skin_tones.py tests/test_skin_mask_eye_whites.py -q

   With `VF2_SKIN_WORKBENCH` set, the two freshness tests run steps 2 and 3 on a tmp copy of the workbench and
   compare the result with the shipped masks (the workbench is only read).

## Outputs

- `patcher_assets/skin_masks/*.png` and `masks.json` (and the builder's `src/vf2_skin_masks.json` and
  `work/vf2_skin_masks.json`): the shipped masks. 13 sheets and all 16 `Holiday` masks changed (one, man 53's
  portrait, did not); `carrying` did not change.
- The 2026-12-04 eye-sweep run (`changes.json`) changed 8,589 cells and left 607 for review:
  - descriptions and clothes: 4,215 torso and 25,425 garment pixels no longer toned; 2,363 hand and 1,530 foot
    pixels toned; 3,423 soft edge pixels removed; cloth islands: 2,553 pixels no longer toned;
  - faces: 38,577 brow, lash and pupil pixels, 6,500 lip pixels and 10,528 iris pixels no longer toned; 101,323 eye
    ring, face and face-hole pixels toned (53,262 more the growth reached were the hair's and stayed out); 421 hair
    pixels no longer toned; 35 empty turns seeded; 7,860 soft face pixels made whole; 10,182 face-edge pixels
    reached last; 4,875 eye-white pixels no longer toned;
  - arms and legs: 29,005 limb and 739 hole pixels toned; sweep: 600 specks removed, 1,969 added;
  - left after the run (all 0): torso, garment, hands, feet and features.
- Against the masks shipped before the sweep: every head row changed (VF2 eye whites toned: 2,335 before, 0
  after); bodies 32 men's and 21 women's rows, actions 35 and 18, sit 31 and 17, highrez 34; the Holiday outfits
  in 8 to 55 of their 56 frames.
- The owner's check, listed in `review list.txt` and changed by nothing: 11,591 untoned skin-coloured body pixels
  touching the skin, 8,528 on faces (most are the edges of hair strands and brows) and 551 toned head pixels where
  the other heads are hair or background.
- Known leftovers, for the owner: man 36's khaki trousers keep a toned patch beside his swinging hand in two
  walking frames; woman 37's print stays toned on her sleeve and in a few skirt pieces that touch her hands; the
  pajamas (woman 53) keep a few toned snowflakes in some walking frames and in the two lying frames (54, 55),
  where they touch her hands.
