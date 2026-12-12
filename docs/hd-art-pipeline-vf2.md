# HD art for Virtual Families 2: how it is made

Branch `feat/hd-art-pipeline`. The pipeline code (`src/hd_art_pipeline/__init__.py`, `hd_art_build.py`) is the VV
patcher's, copied byte for byte from Lorsieab2/Virtual-Villagers-Fun-Patcher `feat/hd-art-pipeline-vv1` at
61a2c3b02ab5278f50108ca3abf159960c6aabd0. `PIPELINE_SOURCE.json` records the commit and git blobs, and
`tests/test_hd_art_pipeline_vf.py` checks them. Never edit those two files here: a change goes to the VV patcher
first. VV's own guide is `docs/wip/hd-art-pipeline.md` on that branch.

This patcher's part is `src/hd_art_pipeline/vf2_config.py`, plus `vf2_patcher_images.json`, which holds the
patcher's own image records.

## The owner's decisions (2026-12-11)

- HD art is off in Default Patches. Owner's Defaults turn it on at 4x, with the AI 4K Filter at Strength 50.
- Every picture the game can draw gets art. A picture is left out only with evidence that it is never loaded.
- The art is made once, shipped pre-made and cached. Nothing is upscaled on the player's PC.
- The art is kept in the repo: `assets/hd_art/vf2/2x/` and `assets/hd_art/vf2/4x/`, each holding `listing.json`
  and the PNGs unchanged. Commit one game and scale at a time, and keep every file under 95 MB. The cache
  (`assets/hd_art/cache/`) is not committed.
- Skin tones in HD: the mask plus a per-tone LUT, applied to the HD sheets.
- VV builds the in-game renderer first, and VF adopts it later.

## Cell sizes (checked against the game)

The cells come from the image table in `src/vf2_game_pictures.json` (ImageList, read from the B200 objects). A
cell is the width divided by the columns, and the height divided by the rows, using integer division
(`vf2_game_pictures.entry_cells`, run against the game in `tests/test_game_pictures.py`).

| sheet | cut per file | cell |
|---|---|---|
| male/female_heads00.png, 10.png (two files across) | 12 x 50 | 56 x 56 |
| bigheads00.png, 10.png (two files across) | 6 x 50 | 99 x 94 (the bottom 10 rows are never drawn) |
| male/female_bodies00.png | 32 x 50 | 91 x 91 |
| male/female_actions00.png | 15 x 50 | 91 x 91 |
| male/female_sit00.png | 9 x 50 | 91 x 91 |
| pet_grid.png | 76 x 14 | 90 x 70 |
| carrying.png | 13 x 7 | 56 x 56 |

Forty grids do not divide evenly. Examples are the buttons, the two-cell bed strips and the sofas. The engine never
draws the leftover pixels, and the listing records them as `unused_remainder`.

### The patcher's own image records

The patcher adds 910 image records of its own, kept in a second array in the linked executable:

- furniture strips of 2 or 4 cells;
- the VF3 TV animations, 6 x 3 grids;
- icons and per-frame body files, 1 x 1.

`scripts/hd_art_patcher_image_table.py` reads them from a built "All Enabled" exe into
`src/hd_art_pipeline/vf2_patcher_images.json`. The current file is from B212. Run the script again when a build
adds pictures:

```
python scripts\hd_art_patcher_image_table.py --zip <VF2-Bnnn-Release.zip> --member "VF2-Bnnn-Release/Virtual Families 2 Fun Patcher Files/payload/Virtual Families 2 - Modded Bnnn - All Enabled.exe"
```

## Coverage

There are 7,318 pictures, about 205 megapixels at 1x:

- **Game pictures (647):**
  - every image table file the game has;
  - the files loaded by name: the map tiles, SPLASH_BG.jpg and mainToolTray.png;
  - the 4 fonts, as glyph atlases (boxes from `vf2_art_fonts`, spacing 0).
- **The patcher's own pictures (6,671), from the release's payload:**
  - `payload/Images/**`, installed into the game's Images. This includes about 5,900 per-frame outfit body files
    and the furniture, icons and TV animations. Each is cut by its patcher record, or by the stock record of the
    same name.
  - `OptionalVisualMods` and `Original Virtual Families 2 Assets`, cut like the picture of the same name. The
    restore copies that equal a stock picture byte for byte are skipped.
  - The 4 UnicodeText letter sheets, as glyphs from their .txt files.
  - The family tree backgrounds, from `src/family_tree_backgrounds`.

These are left out, each with evidence:

- main_BG.png, VD_BG_2.png, MenuBtnCurrency2.png and the DRM folder: the "unused" list in
  `vf2_game_pictures.json` (no code names them).
- `payload/SkinTones`: masks, which the game never draws.
- Image table entries whose file the game does not have (lightsourcemask180x8.png, ...).

There are 36 patcher pictures with no image record. They are drawn whole and listed whole: the custom map images,
the Clean Install copies, MapX1Y1.png, EastCPUAnimLg.jpg and the menu bar.

## Making it (PowerShell; run each step as its own heavy job)

The source is a copy of the game's Images folder, with the release's patcher folder copied beside it.

```
robocopy "<Virtual Families 2 folder>\Images" "<work>\vf2_source\Images" /E
# then unzip "<VF2-Bnnn-Release.zip>\VF2-Bnnn-Release\Virtual Families 2 Fun Patcher Files\payload" to
#   "<work>\vf2_source\Virtual Families 2 Fun Patcher Files\payload"

cd <repo>
$env:TEMP = "C:\hdtmp"; $env:TMP = "C:\hdtmp"

# samples, for the owner to check first
<venv>\Scripts\python.exe -u scripts\hd_art_samples_vf.py --game vf2 --source "<work>\vf2_source" --models "<onnx folder>" --out "<new Downloads folder>" --threads 2 --gpu 0

# the full art, one scale per job, written to assets/hd_art/vf2/<k>x/
cd src
$env:HD_ART_MODELS = "<folder with scale2x.onnx and scale4x.onnx>"
<venv>\Scripts\python.exe -u -m hd_art_pipeline.hd_art_build --game vf2 --source "<work>\vf2_source" --out ..\assets\hd_art --scales 2 --threads 2 --gpu 0
<venv>\Scripts\python.exe -u -m hd_art_pipeline.hd_art_build --game vf2 --source "<work>\vf2_source" --out ..\assets\hd_art --scales 4 --threads 2 --gpu 0
```
