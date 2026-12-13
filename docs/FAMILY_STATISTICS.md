# Family Statistics (vf2stats_b200.dll): the rows, where each number comes from, and the same-family rules

The patch **Family Statistics** (setting `family_statistics`, an Optional patch, on by default, **requires the Family
History log**) is the Virtual Villagers Fun Patcher's Village Statistics (`native/statistics_export/` in that repository) for
a family game. At every successful save of a family slot it writes a plain text file beside the save:

    <save folder>\Virtual Families 2 Patcher\Save <N>\Statistics\Family Statistics.txt     the statistics
    <save folder>\Virtual Families 2 Patcher\Save <N>\Statistics\Family Statistics.dat     which family they are

Nothing is written into the save. **Not live tested**: the counting, the same-family rules and the files run in
`tests/test_b200_family_statistics.py` through `runtime/native/b200stats/family_stats_harness.cpp`, which includes the very
`family_stats.h` the DLL ships; the Save slot it is called from is pinned and proved (`runtime/tools/gen_b200_history_sites.py`, pin `gs_save`),
and what the Family History DLL hands over is read from emulated game memory (`B200History_TestStatisticsSave`).

## Where the numbers come from

Virtual Families 2 keeps no history in its save (docs/vf2-save-format.md section 9), so the counted rows are read
from the slot's own **Family History log** (`docs/FAMILY_HISTORY.md`), which writes every family event as it happens.
The "now" rows are the game's memory at the save. Each row counts exactly what its label says.

| Row | Source |
|---|---|
| Family members at home | the household slots now: active, not left home, health above 0 |
| Oldest family member at home | the greatest age (years) among them, every one at that age named |
| Current generation | the Family Tree's generation (the number the log writes as "Generation:") |
| Generations begun | `Generation` and `New Generation` records |
| Babies conceived | `Conception` records |
| Babies born | `Birth` records (one per baby) |
| Single births / Babies born as twins / Babies born as triplets | their `Born as:` line |
| Marriages | `Marriage` records |
| Remarriages | `Remarried: yes` |
| Same-sex marriages | the family member's and the spouse's `Sex:` lines are the same |
| Divorces | `Divorce` records |
| Family members who joined | `Arrived` records, then one line per `How:` |
| Family members who left home | `Left Home` records, then one line per `What happened:` ("... is going to college!" as "Went to college") |
| Deaths | `Death` records, then one line per `Cause of death:` (the game's own words) |
| Oldest age at death | the greatest `Age at death:`, with the name |
| Family members revived | `Revived` records (Revive a Family Member), and an older `Arrived` record whose `How:` starts `Revived` |
| Family members renamed | `Renamed` records (a rename in the Details box) |
| Random Events / Email Events / Popup Events | `Random Event` records and their `Email Event:` / `Popup Event:` line |

**Left out, because Virtual Families 2 does not record them and a guess is not a count:** money earned and money
spent (the save holds only the balance), careers reached (no history of promotions), and anything before the Family
History log began (the backfilled `Family Tree` record has no dates or events and counts for nothing). A revival
is a `Revived` record (Virtual Families 1's layout); before 2026-12-03 it was an `Arrived` record (`How: Revived (Revive
a Family Member)`), and such an old record counts as a revival, never under who joined. Virtual
Families 2 has no family surname: the file names the family by the player name the save holds, as the log does. The Villagers-only
rows (food gathered, tech points, mushrooms, stews, puzzles, Village Elders, graves) have no family equivalent.

## Which records are this family's

A record is the family's from its **start**: the log's first record; or the record after the last `Evict Family` or
`Start Over` (everything before Evict Family belongs to the family that left); or, when the family at home changed and
the log saw no such record (it was off), the end of the log at the save that found the change -- from then on only.
A new family or Start Over deletes the slot's `Save <N>` folder through `vf2history_b200.dll` (Backups and pictures kept), so a new
family's statistics begin with its new log.

## The same family (Virtual Villagers' roster rules, for Virtual Families)

The `.dat` holds the family at home at the last save: each person's household slot, a fingerprint of sex, head and
body (what renaming does not change) and the whole name, and how many records the log held at that save. At the
next save:

- any person in the same slot with the same fingerprint means **the same family** (births, deaths, renames);
- with no fingerprint match, people in the same slot with the same name are the same family only as a strict
  majority of the smaller family (names repeat; a look can change with Change Appearance);
- an heir the log named since the last save (a `New Generation` record, or a `Generation` record with `How: Heir ...`
  or `How: Adopt New Person`) who is at home now means **the same family**: Next Generation after the parents died
  and the children left home shares nobody with the recorded family, and is still the family (a founder is never an
  heir);
- nobody shared means **a new family**: the old `.txt` and `.dat` are moved aside as
  `Family Statistics.previous-family-<ticks>-<n>.txt` / `.dat` (never deleted, never over another file);
- nobody at home (on either side) gives nothing to compare: the same family, and the recorded family is kept;
- a `.dat` that is not a valid `VF FAMILY STATISTICS v1 game=2` file is **never the same family**: it is moved aside
  as `... .unreadable-<ticks>-<n>.dat`, never overwritten, and nothing of an unknown family is credited;
- a `.dat` that cannot be opened (another program holds it) writes nothing at all; the next save tries again.

## The files

- Every Family History file the log writer can make (up to 4,096) is read, one file at a time.

- Each file is written whole to `<name>.tmp`, flushed, then put in place in one step.
- A file open in another program is **never replaced**: the temporary file is removed and the old file stays. When
  only the statistics file is held, the state is still written and the next save writes the statistics.
- For a new family the old state is moved aside first and put back if anything after it fails, so a failed save
  leaves the next save to find the change again.
- The state file's first line is its version, `VF FAMILY STATISTICS v1 game=2`; another version is never read.

## How it is called

`vf2stats_b200.dll` holds no game address and installs no hook, and **no executable byte changes for it** (no matrix
rebuild is needed for this feature). `vf2history_b200.dll` (Family History log), which the executable's `.vf2hist`
loader already loads and which already reads the family from the game, loads it while its own switch `vf2stats.ini`
says `[Patches] FamilyStatistics=1` (the patcher places the DLL and the ini only while Family Statistics and the Family
History log are both on), and only then chains theGameState's Save vtable slot 14 (+38h): the stock
`theGameState::Save` (found by the new `gs_save` pin) or the Time Controls DLL's handler. After a successful `Save(N)`
for N = 1..5 (never the settings file 0 nor the backup N+20) it hands `B200Stats_AfterSave` the slot folder and the
family at home (`runtime/native/b200stats/family_stats_live.h`).

The new `gs_save` pin is searched for by the Family History DLL whether or not Family Statistics is on (the resolver
proves every pin before anything installs); it is proved on the core variant and on two other B200 matrix variants.

## Live checks still pending

- The file written at a real save, in the right slot folder, with the family's own numbers.
- A new family adopted in a used slot, Start Over, and Evict Family followed by a new family.
- The Save slot chained together with Time Controls, Up to 28 Children, Outfit Pictures and Revive.
