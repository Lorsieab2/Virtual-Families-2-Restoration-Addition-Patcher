# Virtual Families: lag on popups and screen changes (findings, 2026-12-10)

Scope: VF1 v1.13 and VF2 B212, as released (AI 4K Filter at Strength 50, Big Game Window, companion DLLs).
Nothing was pushed. The owner's saves and installs were not touched (see "Safety" at the end).

## How it was measured

- Test copies only. `speedtest\vf1-vanilla` is a copy of the suite's vanilla input. It was patched headlessly with
  the released 1.13 patcher (`vf1_patcher.py apply`) in two ways:
  - `vf1-all`: Select All plus Skin Tones and Change Sex. This is the Owner's Defaults set of patches; the sliders were
    left at their defaults, which do not affect speed.
  - `vf1-min`: only Fix Vanilla Game Bugs, Big Game Window and the filter. This is as close to the stock game as the
    probe allows.
  - Each copy's exe was renamed (`VF1 Speed Probe*.exe`), so it saves to its own new `Documents\LDW\VF1 Speed Probe*`
    folder.
- A scratch "speed probe" build of vf1sharp.dll (`#ifdef VF1_PROBE` in `speedtest\vf1-proto\native\vf1sharp\vf1sharp.c`,
  never shipped) records, from QueryPerformanceCounter:
  - each frame's length;
  - the time spent in our SDL_UpdateTexture hook (the upload);
  - the time spent in SDL_RenderPresent (the filter's draw plus Present, or SDL's own present);
  - the time the game slept in SDL_Delay;
  - every IMG_Load, with its file name and duration.

  `VF1_PROBE_MODE=off` keeps the hooks but lets SDL draw, which gives a "filter off" run.
- Window: 1024x768 (Big Game Window), driven by messages posted to it (`speedtest\bench.py`, `drv.py`). The owner's
  mouse was never moved. Each run opens and closes Options 6 times, then opens and closes Help 6 times. Two runs at
  1700x1300 forced the filter's 4x path.
- Analysis: `analyze.py`, `actions.py`, `breakdown.py`. Raw CSVs are in `speedtest\runs\`.
- **Caveat: the machine was 87% busy** (24 threads, the VF2 rebuild and other sessions were running). Absolute
  numbers are noisy, and only the differences that repeat across runs are trusted below. The game window was not in
  the foreground, so the game throttles itself (about 45 ms a frame, mostly asleep). In the foreground the stock pacing
  is 33 ms: `mov [esi+74h], 21h` at 0x408606 in ldwGame's window setup, used by the frame pacer at 0x4092D0.

## What the numbers say

### 1. The game itself already "caches all graphics once": nothing is loaded on a popup or a screen change (VF1, measured)

- Every image the game uses is loaded exactly once, at the title screen, before the first click. 168-179 IMG_Load
  calls per run, each file once (`runs\r2-*.csv`, kind 1). The loader is 0x40B350, called from the start-up preload.
- On an idle machine the preload costs about 2.4 s; on this busy machine it cost 3.6-10 s. Examples from
  `runs\explore.csv`:
  - `male_bodies00.png` and `female_bodies00.png` (2912x4550): 360-390 ms each;
  - `*_actions00.png`: 175-200 ms;
  - `*_sit00.png`: about 117 ms.
- After that point, the Options popup, the Help screen, the name dialog and their closes load **no files**. Their
  stalls are not file loading.
- VF2 is the same engine. Its image loader (0x40BE30, IMG_Load / IMG_LoadTyped_RW) has only 3 callers, the same
  start-up shape as VF1's, and it has the same 33 ms pacer (`mov [esi+74h], 21h` at 0x408F46). VF2 was not run live:
  its release zip was being rebuilt.

**Answer to "cache all the graphics once and load once at runtime":** the stock games already do this for their own
art, so it would not remove the popup or screen-change cost measured here. What is not cached up front is our
companions' derived art: the skin-tone rows, the toned-sheet masks and new text glyphs (see 4 and 5). Pre-warming those
is the right form of the owner's idea.

Art totals, from PNG/JPEG headers (`speedtest\uniq.py`, `artsize.py` in the scratchpad):

| | files | on disk | pixels | decoded RGBA | 4x RGBA | 4x BC7 (1 B/px) |
|---|---|---|---|---|---|---|
| VF1 | 249 | 40 MiB | 87.8 M | 335 MiB | 5.2 GiB | 1.31 GiB |
| VF2 | 651 | 64 MiB | 114.4 M | 437 MiB | 6.8 GiB | 1.71 GiB |

- Loading everything at start: the decoded art is what the game already loads, in 2.4 s (VF1 idle machine).
- A 4x set cannot be used by these games as they are:
  - **The games draw every sprite on the CPU into one 800x600 picture** (SDL_UpperBlit / SDL_FillRect into a surface,
    then one SDL_UpdateTexture a frame). There is no GPU sprite path for 4x art to feed. Using 4x art means a whole
    new GPU renderer: the Upscaled Art companion idea in `native\common\upscaled_art.h`.
  - Both exes are 32-bit and **not Large Address Aware**, so they have a 2 GB address space. 5-7 GiB of 4x RGBA cannot
    be held. 1.3-1.7 GiB of BC7 would have to live on the GPU.
  - **Direct3D 9, which the filter and SDL use, has no BC7** (BC7 needs Direct3D 11). D3D9 offers only DXT1-5, about
    2.6-3.4 GiB for 4x.
  - Loading 4x art would take roughly 16x the decode work, 30-40 s at the measured rate, unless it is pre-compressed
    on disk and streamed.

### 2. The AI 4K Filter's per-frame cost on the game's thread (measured; kit and VF companion)

Steady-state medians, 1024x768:

| setup | upload hook | present | asleep in SDL_Delay |
|---|---|---|---|
| filter off (all patches) | 0.9-1.8 ms | 1.0-1.6 ms | 41-42 ms |
| AI 4K 50 | 3.6-7.2 ms | 1.9-6.2 ms | 23-34 ms |
| Pixel-Sharp | 2.9-6.3 ms | 1.5-4.2 ms | 24-41 ms |

- The filter adds **about 5-10 ms to every frame of the game's thread**. In a steady frame that is hidden by the sleep.
- On the frame where a popup opens or closes, the upload spikes to **15-30 ms** with the filter on, against about 7 ms
  with it off. The present spikes to 10-15 ms. That spike lands on top of the game's own popup work (3 below): this is
  the part of the lag the filter adds.
- The cause is the upload, `sp_upload` (`native\common\sharp_picture.h:289-299`). It locks **one** D3DUSAGE_DYNAMIC
  texture with D3DLOCK_DISCARD every frame and waits whenever the GPU is still reading the previous frame from it. A
  1.9 MB memcpy alone is about 0.3 ms. Every popup or screen change is a frame where the whole picture changes, so the
  passes are heavier and the wait is longer.
- `vf1sharp.c:349-355` (VF2: `b200sharp.c:443`) also runs SDL's own SDL_UpdateTexture every frame ("SDL keeps a
  current picture, always"). That is a second 1.9 MB copy into a texture nothing draws, measured at about 1 ms.
- At 150% Windows scaling the game is not DPI-aware, so the filter renders at 1024x768 logical and DWM enlarges it.
  The 4x path ran only in the forced 1700x1300 runs. There, steady present was 1.7-4 ms and the upload 4-6 ms: no
  worse than 2x.
- The filter does **not** rebuild anything on a popup or screen change. The device and textures are rebuilt only when
  the client size changes (`sharp_picture.h:280-286`). The shaders are precompiled (fxc headers). There is no full-frame
  CPU pass and no resample on the CPU. FP's measurement of "25% of a core while maximized" fits this upload wait plus
  the present.

### 3. The game's own popup and screen-change work (measured, filter off, minimal patches)

- The worst frame on a popup open or close is 45-80 ms. Of that, 15-75 ms is the game's own work (not sleep, not
  upload, not present), and 45-380 ms of extra work is spread over the 1.5 s after the click.
- This appears with only the minimal DLLs and the filter off (`runs\r2-min-off`), so it is the stock game: dialog
  construction, layout and text drawing.
- It is the same order with every companion loaded and the filter off (`runs\r2-all-off`). At the title screen, the
  companions add nothing measurable.

### 4. Companion DLL work on popups (code audit; not reachable from the title screen, so not measured live)

Ranked by expected cost:

1. **Saving.** The VF1 game's own dialogs call SaveCurrentGame (0x4238E0); VF2's added events call it at
   `work\patch_mobile_furniture_pack.py:21957` and `:21996`. Every companion's save hook then does blocking I/O:
   - vf1skin `GameStateSave` (`vf1skin.cpp:2550`) reads and hashes the 111 KB save up to 4 times, then calls
     FlushFileBuffers (`:2415`) and MOVEFILE_WRITE_THROUGH (`:2418`).
   - vf1kids and vf1revive do the same (`vf1kids.cpp:885/905`, `vf1revive.cpp:699/716`).
   - vf1slots flushes (`:593`).
   - vf1fun makes 15 WritePrivateProfileStringW calls (`features.inc:128-131`); each rewrites the whole ini.
   - vf1logs, then vf1stats `FsAfterSave` (`family_stats.h:624`), re-reads the whole Family History (about 3x) and
     flushes.
   - VF2 has the same set (`b200layers.cpp:740`, `b200outfits.cpp:685`, `b200revive.cpp:390-417`, and others).
   - That is 6-9 forced flushes per save. **The saves are in `<local path>`, a
     OneDrive-synced folder**, where a flush and a write-through rename are slow and OneDrive can hold the file. Each
     open-retry loop then sleeps `Sleep(250)` up to 4 times per DLL (`vf1skin.cpp:2266`, `vf1kids.cpp:552`,
     `vf1revive.cpp:407`, `vf1slots.cpp:521`, `outfits.inc:253`; VF2 `b200layers.cpp:548-561`, `b200skin.cpp:2663`,
     and others).
   - Estimate: 20-80 ms per save on a local SSD. On OneDrive it can be **whole seconds** when a retry sleeps.
2. **Family History on every event popup close.** `vf1logs.cpp:1752` EventRecord, then Write (`:537`). VF2:
   `b200history.cpp:1815-1834`, then WriteNow (`:921`).
   - `NextNumber` (VF2 `b200history.cpp:897-916`, VF1 `vf1logs.cpp:513`) re-reads **every** history file (up to 1 MB
     each, up to 4096 files) and scans it byte by byte, on every record.
   - The cost grows with the family's age: about 1-20 ms per record, 1-3 records per event.
3. **Skin-tone rows built on the game's thread inside the blit** (`vf1skin.cpp:1968` SwapBlit, then RowFor `:1934`,
   then MakeRow; VF2 `b200skin.cpp:2118-2253`).
   - The first time a person's row is drawn at a tone (a portrait popup, the Details screen, a new outfit),
     `Lips` (`:1736`) converts **every pixel of every cell** to OKLab. That includes the about 80% that are transparent
     (heads row: 672x56 = 37.6k pixels, only 6.7-8.5k opaque, measured with `uniq.py`).
   - Each conversion uses a 40-step Newton cube root three times (`:991`) and atan2/hypot/sin/cos.
   - Estimate: 10-40 ms per new head row. It is cached afterwards (1024 rows).
   - `LoadMask` (`:852`) also reads the game's whole sheet PNG (1-5.8 MB) and FNV-hashes it byte by byte, once per
     sheet per session: about 20-60 ms on the first toned draw of each sheet.
4. **New text glyphs** (vf1text `glyph_gdi.inc:220`, VF2 `b200unicode.cpp:536-595`). Each new glyph costs a DC, a DIB
   section and a font, about 0.2-1 ms. The first use of each font object also reads and decodes a PNG
   (`b200unicode.cpp:830-896`). Cached afterwards.

Cleared: no companion calls SetWindowPos or does DPI work on a popup. vf1bigwindow and vf1winrestore act only at
start-up and on WM_SIZE. Nothing loads a font file per popup. vf1gamelog keeps its handle open. Custom events, the ini
and Pending Events are read once. The patch popups (`VF2EventPopupShow`) make no DIBs or file reads.

## Fixes

| # | Fix | Where | Expected gain | Prototype |
|---|---|---|---|---|
| A | Upload into a ring of 3 dynamic textures in turn, so the copy never waits on the GPU | **picture kit** (`sharp_picture.h` sp_upload / sp_make_device / sp_free_device) | removes the upload wait: measured with B, steady upload 2.0 to 0.6 ms, popup-frame upload peaks 11 to 2-6 ms | yes |
| B | Skip SDL's own SDL_UpdateTexture while the filter draws; hand SDL the last picture only if the filter stops | VF companions (`vf1sharp.c`, `b200sharp.c:443`) and the kit's other includers | about 1 ms a frame | yes |
| C | Skip the draw and Present when the 800x600 picture is identical to the one on screen (row memcmp, about 0.2 ms) | VF companions (or the kit's sp_show) | 5-10 ms on every still frame (paused, menus, still popups); nothing on animated screens | yes |
| D | Save hooks: one write per DLL, no read-back or re-hash of the whole save; drop FlushFileBuffers and WRITE_THROUGH on the hot path (or move the sidecar writes to a worker thread); never Sleep(250) on the game's thread (retry from a worker) | VF companions (vf1skin, vf1kids, vf1revive, vf1slots, vf1fun outfits/features, vf1stats; the b200 set) | tens of ms per save, seconds on OneDrive with a held file | no (design change) |
| E | Family History: keep the per-kind counters and the newest file's index and record count in memory after the first scan; append only | VF (vf1logs `NextNumber`/`NewestFile`, b200history `:870-916`) | 1-20 ms per event popup, growing with family age, down to under 1 ms | no |
| F | Skin rows: pre-warm each living person's rows at their tone on a worker thread after load (the right form of "cache once"); run Lips' OKLab only on the cell's skin and lip-ring pixels; use a fast exact cube root (or a per-colour memo, measured 2.4-2.9 px per colour) | VF (vf1skin, b200skin; shared with the VV skin code) | 10-40 ms per first portrait, down to 0 on the game thread | no |
| G | LoadMask: compare the sheet's size and a stored hash of a few KB, not the whole PNG; or do it during the title preload | VF (vf1skin, b200skin) | 20-60 ms per sheet, once a session | no |
| H | vf1fun features.inc: write the 15 ini keys with one WritePrivateProfileSectionW | VF1 | a few ms per save | no |

Kit fixes (the FP chat owns `native\common\sharp_picture.h` and `.hlsl`):
- A, the ring of upload textures.
- Optionally C inside `sp_show`, for the includers that use it (FT/PT).
- B applies to every includer that wraps SDL_UpdateTexture: Plant Tycoon's SDL renderer too.
- FP's "pre-upload art" fix for Plant Tycoon does not transfer: VF composes on the CPU, and its art is already
  preloaded.

VF's own DLLs: B, C (in vf1sharp.c and b200sharp.c), D, E, F, G and H.

## Prototype

Local worktrees, not pushed:
- `<local path>` (branch `perf/lag-proto-vf1`)
- `vf2-proto` (branch `perf/lag-proto-vf2`, unchanged)

Files:
- `native\common\sharp_picture.h`: fix A, `SP_FRAME_RING` 3.
- `native\vf1sharp\vf1sharp.c`: fixes B and C, `SPEED 1/2`, `sp_hand_back` and `sp_same_as_shown`. The probe is
  inside `#ifdef VF1_PROBE` only.
- The release build (`native\build_sharp.bat`, /W4 /WX) compiles cleanly. The probe build: `speedtest\build_probe.bat`.

A/B, same busy machine, `runs\r3-*`:

| run (title screen, 1024x768) | frames recorded | frames drawn + presented | steady upload | steady present | worst popup frame: upload / present |
|---|---|---|---|---|---|
| base AI 4K 50 (released kit) | 703 | 703 | 1.99 ms | 1.06 ms | 2.9-4.5 / 5-13 ms |
| fast AI 4K 50 (A+B+C) | 348 | 43 (12%) | 0.61 ms | 0 (skipped) | 3.4-6.9 / 2.5-2.7 ms |
| base Pixel-Sharp | 516 | 516 | 2.46 ms | 1.06 ms | 11.1-11.4 / 4.6-7.7 ms |
| fast Pixel-Sharp (A+B+C) | 909 | 74 (8%) | 0.66 ms | 0 (skipped) | 1.9-5.9 / 0-4.5 ms |
| fast, filter off | 1187 | 1187 | 1.20 ms | 1.04 ms | 1.6-2.3 / 1.4-7.9 ms |

- These runs were short. The start-up preload overlapped part of each run on the busy machine, so read them as
  indicative.
- During this run the machine was quieter than during 2, so the base numbers here are lower than in section 2.
- Popup frames with the fast build stayed at 45-48 ms (the game's own pacing). The filter's share on those frames fell
  to a few ms.
- **Not verified by eye:** the screen captures for the visual check caught another session's game window on top of
  ours. Before shipping, check C with a real look: still popups, the cursor, a resize and alt-tab.
- The cursor is drawn by the game into the picture, so it counts as a change. A window uncovered after being hidden
  relies on DWM keeping the last frame.

The kit's SHA256SUMS check (tests/test_picture_kit.py) will fail on the changed `sharp_picture.h` until FP takes
fix A into the kit. The harness tests were not run.

## Safety

- `Documents\LDW` folder times were recorded before testing (`speedtest\ldw-before.csv`) and compared afterwards:
  all pre-existing folders unchanged (0 of 54 differ). New folders: the two below, plus `VV5 Speed Test` and `VV5 Vanilla Speed Test`, which are not from this session.
- The only new folders are `VF1 Speed Probe` and `VF1 Speed Probe Min`, made by the renamed test exes. They were left
  in place.
- Every game window was closed with WM_CLOSE and exited normally.
