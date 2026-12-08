# Game Mechanics window

The Tools tab's **Game Mechanics...** link (the Game section, with its "?" guide `game_mechanics`) opens a read-only
window of Virtual Families 2's hidden rules. The window is `src/vf2_game_mechanics_window.py`; its lines are
`src/vf2_game_mechanics.py`; their source is `docs/game-mechanics/spec.md`, the research spec of the B200 core
executable (every patcher option byte 0). It is modelled on the Virtual Villagers patcher's Game Mechanics window.

## Layout

- The intro, then the line that explains the labels, then a link to each group (3 to a row, so all fit the window
  at its smallest). A click scrolls the page to that group's heading.
- The page: a read-only Text box with its own scroll bar that takes the rest of the resizable window. Each group
  is a heading; each line a bullet, a detail an indented dash under the line before it.
- Every line shows its label right after the bullet, in capitals and its own colour:
  **VERIFIED-E** (green: the game's own routine was run as linked, emulated, with the game's inputs and every
  outcome counted over the game's own rand), **VERIFIED-C** (blue: read from the game's own code on a call path
  traced from the running game) or **UNCONFIRMED** (red: not yet shown either way).
- Groups, in order: Time and ageing; Needs and upkeep; Health and sickness; Old age; Pregnancy and babies;
  Careers (with every career's pay per real hour at each level); Money and interest; Leaving home; Dating, marriage
  and the next generation; Island events (every event of the shipped game); Weather; Messes and malfunctions;
  Collectibles; then the store, in the store menu's order: The store: prices and buying; Food and Medicine; Flea
  Market; Special Upgrades; Services; Home Renovation; Career upgrades; Furniture and Accessories; Pets; Clothing
  and Hairstyles (every item the store sells has its own entry: price, the Health Plan or Food Club price, uses,
  the exact effect with its numbers and odds, who it acts on, how long it lasts and its generation lock; the
  patcher's added rows say so); and Chance and timer index.
- Times are real times at the game's normal speed. Game-clock timers stop while paused; real-time ones do not.
- Patcher options (Older Villager Mortality Curve, Allow Older Pregnancies) are shown as options, both ways.
- The page describes the game with the patcher applied (the intro says so). Where the unpatched game differs, a
  "With the patcher:" line is followed by an "Unpatched game:" line, each with its own label and evidence. The
  unpatched game is the stock executable, `work/vanilla_runtime_payload/Virtual Families 2.exe` (sha256
  1582d9e8...), compared routine by routine (spec section 22). Two rules differ: the Flea Market and the Special
  Upgrades page. Everything else on the page is the same unpatched, and adds nothing.

## Live: countdowns, Refresh, Auto-refresh, Browse... (2026-12-08)

Ported from the Virtual Villagers patcher's window, with its labels (spec section 26):

- A running symptom's or food group's end on the Family members page shows a live countdown right after its date,
  e.g. "8 December 2026, 14:05 (in 12 min 03 s)"; at zero ", due now (refresh to see the new state)". One timer
  (1 second) ticks every countdown and reads no file. Only real-time stamps the save keeps count down; the age
  clock's timers (a birthday, a pregnancy, career progress) and the autosave get none, since the save cannot say
  when they are due.
- Under the family: when the save was last written; in red, when the game is running, that the values are from
  that last save (the game saves on a clean quit and every 2 real-life minutes by its autosave).
- **Browse...** beside the family picks the game's exe for its save folder, kept in the patcher's settings file
  (`game_mechanics_exes`), never in the save.
- At the bottom: **Refresh** (reads the families and the save again, keeping the family and the scroll position),
  **Auto-refresh every 30 seconds** (off by default) and **Close**. Closing cancels the timer and every callback
  the window scheduled. Tests: `tests/test_game_mechanics_live.py`.

## What it does not do

It writes no save, install, log or data file; the only file it writes is the patcher's own settings file, when
Browse... picks an exe. The rules are the same page for every family; the only save it reads is the one of the
family chosen at the top, for the Family members group (`src/vf2_game_mechanics_family.py`: every person with the
values their villager record holds, read with `vf2_save_reader`, and the whole names from the patcher's Names
file). The Tools tab opens one at a time.

## Words

Family members, never the code's word for them (a test refuses it outside the patcher options' own names). The
window describes the game as it runs; it never calls a rule a bug or says the patcher fixes it.

## Rules settled for the window (2026-10-25)

Each was run as linked on the B200 core executable and is pinned by `tests/test_game_mechanics_b200_exe.py`
(set `VF2_B200_CORE_EXE` to the core build's `Virtual Families 2 - B200.exe`; skipped otherwise):

| Rule | Result | Where |
|---|---|---|
| Time away | up to 31,000 s in full; 31,000 s to 24 h away credits 31,000 s (51 units); more than 24 h credits 24 h (144 units); saved paused credits nothing | `AllVillagersTimeflowUpkeep` 0x4C4D29..0x4C4D8F |
| Paused clock | `SetSpeed(999)` stores speed 0; `Seconds()` returns the banked value | 0x468B80, 0x468B00 |
| Fifth food-group slot | a family member without a career counts one more group whenever the Grains slot's expiry is set (low byte non-zero), even after it runs out; old age, illness, health and happiness all use the count | `FoodGroupsActive` 0x4CB870 |
| Interest | at most 2 missed game days are paid | `CMoney::UpdateInterest` 0x481D80 |
| Brokerage Account | owned and bought again: 1%; then +2 points per purchase back to 11% | `HandlePurchaseItem` 0x48C110 -> 0x4B8B50 |
| Malfunctions | the 2-second step rolls 1 in 800 and picks one at speed 10 and while paused | `UpdateScene` 0x4A266E..0x4A28F9 |
| Flea Market | lists all 36 goods; never rotates (the stock 6-hour rotation is unreachable in B200) | `VF2GetExpandedFleaMarketCount` 0x4B9A90 |
| Special Upgrades page | 10 items, with the Brokerage Account, Food Club, Health Plan and Lucky Rock | `GetCategoryItemCount` 0x46B6D0, category 0x14 |

The unpatched game's lines are pinned the same way on the stock executable by
`tests/test_game_mechanics_stock_exe.py` (it uses `work/vanilla_runtime_payload/Virtual Families 2.exe`, or
`VF2_STOCK_EXE`; skipped otherwise):

| Rule | Unpatched result | Where (stock exe) |
|---|---|---|
| Flea Market | 5 of the 36 goods; the same 5 until it is opened more than 21,600 real s after the last pick, then 5 new; reached from the store menu's Flea Market row | `SetStoreCategory` 0x432050 -> `GetCategoryItemCount` 0x4BB0A0 -> `MaybeUpdateRotatingItems` 0x4BA710 |
| Special Upgrades page | 6 items, none of the four above | `GetCategoryItemCount` 0x4BB0A0, list 0x556E3C |

`python scripts/export_game_mechanics_claims.py <folder>` writes every line with its label and evidence for
review.
