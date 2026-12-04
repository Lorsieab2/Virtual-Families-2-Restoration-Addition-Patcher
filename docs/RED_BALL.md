# Add the Red Ball

The owner asked on 2026-12-04: "Can you readd the red ball item from vf1 into vf2?"

This file records what Virtual Families 1 has, what Virtual Families 2 still has, and what the
**Add the Red Ball** setting changes. No game was started for this research. Everything below was read from
the executables and data files with pefile and capstone.

## Virtual Families 1: the Ball

Source: the unpatched VF1 v1.7 install (read only) and the VF1 patcher repo (origin/main).

| What | Where (VF1 v1.7 executable) |
| --- | --- |
| Item 3 of the item table: the Ball, $10, never used up | the item table; short and long text lines "Ball" and "Long Descrption" (the game's own placeholder, spelled that way) |
| The global CBall object | 0x5021D8 |
| "Ball owned" flag; saved x and y | game state +0x19C; +0x1A0 / +0x1A4 |
| Draw: `ball_shadow.png` (picture id 0xD2) and the first picture of InventoryItems' item 3 | 0x41F4E0 |
| Update: a mouse history of 10 positions, gravity, bounces that lose speed, collision with the walk map (0x8352E0) | 0x41FA00 |
| Drop from the tray: sets "owned" and throws it with the mouse's speed | 0x41FC80, called from the tray's drop at 0x4977F8 |
| Hit test and pick up; back to the tray | 0x41F5D0, 0x41F630; tray add 0x497410 (called at 0x447089) |
| Load from the save | 0x41F440 |

- No family member's behaviour refers to the Ball. `kick_ball.ogg` (eSound_Ball 0xB2 in the sound table at
  0x4F23BC) exists, but the Ball's code never plays it.
- The store never sells it. Item 3 is only the static first entry of the Flea Market specials list
  (0x4F13A8), and the game overwrites that list the first time the store opens (VF1 repo:
  `patcher/vf1_game_mechanics.py`, `docs/game-mechanics/spec.md`). The VF1 patcher's own Flea Market
  (`native/vf1fun/vf1fun.cpp`, FleaMarketItem) also leaves out item 3.

## Virtual Families 2: what is still there

- **Art:** `InventoryItems.png` cell 4 (the red ball) and `ball_shadow.png` (30 x 23) are the same as VF1's,
  pixel for pixel.
- **Item row 3** (stock executable 0x553254; B211 core executable itemInfo 0x574EA4, row 3 at 0x574EEC):
  {item 3, stock 1, uses -1 (never used up), $10, 0, short text 0x39A "Ball", long text 0x39B}. Line 0x39B is
  "Long Descrption" three times, one per line (string record {0x39B, "eString_BallLongDesc", the placeholder,
  no override}; B211 core 0x594BD8).
- **The whole CBall code**, still wired in: theMainScene's DrawScene calls Draw, UpdateScene calls Update,
  HandleMouseDown calls GetBallNearPoint / PickedUp and ToolTray::PickupTool; CToolTray::HandleMouseUp calls
  Ball.Drop when item 3 is dropped outside the tray; DrawToolInHand calls DrawShadow; theGameState::Load calls
  LoadState.
- **Stock and purchase:** CInventoryManager::Reset copies the item table's stock into the counts, so a new
  family has a count of 1 for item 3. GetNumAvailable reads it, and TakeOne lowers it. HandlePurchaseItem, for
  any item below E1h, calls TakeOne and ToolTray.AddItem.
- **What is missing:** no store page lists item 3. The page lists are GetCategoryItemCount and
  GetCategoryItem; the Flea Market is category 0Fh.

## What the setting changes

Only `vf2ball_b200.dll`. No executable, save or game data file changes, so no executable matrix rebuild is
needed. Fix Vanilla Game Bugs' `vf2outfits_b200.dll` starts it (StartFixCompanion) when the file is present
and `vf2ball.ini` says `RedBall=1`.

1. In every patched B200 executable, GetCategoryItemCount and GetCategoryItem start with a call to the
   executable's VF2GetExpandedFleaMarketCount / Item (the "All 36 Flea Market goods" helpers), and use that
   answer unless it is -1. The DLL finds both heads by their bytes (relocated bytes are masked; there is no
   address in the DLL), checks each call and its target, and replaces the two rel32 values, both or neither.
2. Its BallCount and BallItem answer category 0Fh: the count is the page's own count plus one, row 0 is item 3,
   and row n is the page's own row n - 1. This works with "All 36 Flea Market goods" on (36 + 1) or off
   (the game's pick of 5 + 1). Every other page is passed to the executable's helper unchanged.
3. When row 0 is asked, it sets line 0x39B's override (the string manager's own field, found by the key
   `eString_BallLongDesc`) to "A bouncy red ball. Drag it out of the tray and let go to throw it; click it
   to pick it up again. It never wears out." It uses `vf2tr_b200.dll`'s translation when that DLL is present
   (room: 160 characters), and sets it again only if something else changed it.

The price, stock, purchase, tray, throwing, bouncing, pick-up and saving are the game's own code.

### Choices (closest to VF1)

- The name stays the game's own "Ball".
- The game's own $10 (the price sliders and cheats apply as to any price).
- One per family: the game's own stock of 1. After it is bought the row shows the checkmark.
- First Flea Market row, as VF1's first-place special.
- Not a collectible (VF1's isn't either); no family member plays with it (VF1 has no such behaviour).
- New English text in place of the placeholder; translatable.
- On by default; Owner's Defaults ticks it. It needs Fix Vanilla Game Bugs, whose DLL starts it.

## Evidence and checks

- `runtime/b200_ball_sites.py`: the pins and constants.
- `runtime/tools/gen_b200_ball_sites.py`: proves every pin and cross-check on the core executable, resolves
  both sites and the string record exactly once in each of the 32 B211 executables, and writes
  `runtime/native/b200ball/b200ball_sites.h`.
- `runtime/native/b200ball/ball_harness.c`: runs the real test build of the DLL against stand-ins for the two
  heads.
- `tests/test_b200_red_ball.py`.

**Needs a live check:** the row appears with the right price; buying puts the Ball in the tray; dropping,
throwing, bouncing and picking up work in VF2's rooms; the checkmark after buying; the text with and without
translations and Unicode; both Flea Market modes; save and load keep the Ball.
