# The Family History log (vf2history_b200.dll): every record, where it is written, and how each event is seen

One log, the **Family History**, of every family event Virtual Families 2 has, for the Family Tree Maker (the save
forgets a spouse who leaves or dies before any child, every earlier spouse, twins and triplets, causes of death and
how anyone joined or left). The patch **Family History log** (setting `family_history`, an Optional patch, on by
default and ticked by Enable All; Experimental and off until the 26 October 2026 update of B204) installs its own companion DLL, `vf2history_b200.dll`, in `Virtual Families 2
Patcher Files`, which writes each event as it happens, from the game's own memory and with the game's own words
(theStringManager at run time: "Male", "Female", "Nursing", the causes of death, "New Generation", "{name} is going
to college!", "The Talent Scout", "The Little Visitor", "Adoption Services", and each Random Event's own title). The
layout is the Virtual Families 1 Family History log's (VF1 `feat/family-history` a5f7ed9), which is the Virtual
Villagers Fun Patcher's record layout with family words. In Virtual Families the game's random events are **Random
Events**, each an **Email Event** or a **Popup Event**. **Not live tested**: every hook below is proved statically
and emulated, never run in the game.

## The file (per save slot, beside the save)

    <save folder>\Patcher\Save <N>\Logs\History <k>.txt

It opens with `Family: <player name> (Save <N>)` (Virtual Families 2 has no family surname: the player name the
save holds, gs+25ABCh, as Rename Family uses). Each record is a heading `[YYYY-MM-DD HH:MM:SS] <Kind> <n>`
(numbered per kind across all files: `Death 42` follows the highest `Death` in any file), its `  Label: value` lines
(a family member's own lines one step further in), then a blank line. A family member is written as the Virtual
Villagers patcher writes a villager: the name, then the age (in years), sex, head and body. Nothing is rewritten;
after 2000 records the next one opens file `<k+1>` with the header, however large the file is: it is always read back
whole. There is no other file: the earlier spouse and why they left are read back from the log's own Marriage, Renamed,
Death and Divorce records.

The read-only reconciliation (`src/vf2_reconcile.py`, run by every family picker) reads the files in their
numbered run and follows each family member a record names with their looks into the save or its Family Tree; a
Death, Left Home or Divorce record explains only the family member whose name and looks it gives. A file missing
from the run (`Family History 3.txt` with no `2`) is listed, as its later files are never read. It writes only its
report, `Patcher\Save <N>\Logs\Reconciliation.txt`;
this log is never changed by it.

## Every record

```
[2026-10-24 12:34:56] Conception 1        [2026-10-24 12:34:56] Birth 1
  Mother: Ann                               Child: Cid
    Age at conception: 26                     Sex: Male
    Sex: Female                               Head: 3
    Head: 3                                   Body: 4
    Body: 4                                 Mother: Ann
  Father: Bob   (or "Father: (unknown)")      Head: 3
    Age at conception: 27                     Body: 4
    Sex: Male                               Father: Bob   (or "Father: (unknown)")
    Head: 7                                   Head: 7
    Body: 8                                   Body: 8
  Babies Nursing: 2                         Born as: Single birth | Twin | Triplet
  Generation: 1                             Generation: 1

[...] Death 1                             [...] Marriage 2
  Name: Bob                                 Family member: Ann
  Age at death: 27                            Age: 26
  Sex: Male                                   Sex: Female
  Cause of death: Old age                     Head: 3
  Head: 7                                     Body: 4
  Body: 8                                   Married: Carl
  Family role: Parent (married in)            Age: 29
  Generation: 1                               Sex: Male
  Current spouse of Ann: (none)               Head: 5
                                              Body: 6
[...] Divorce 1                             Remarried: yes                       (a remarriage only)
  Family member: Ann                        Earlier spouse: Bob (died|divorced)  (a remarriage only)
    Sex: Female                             Current spouse of Ann: Carl
    Head: 3                                 Generation: 1
    Body: 4
  Divorced: Bob                           [...] Arrived 1
    Age: 27                                 Name: Wren
    Sex: Male                               Age at arrival: 3
    Head: 7                                 Sex: Female
    Body: 8                                 Head: 3
  How: Divorce Spouse                       Body: 4
  Current spouse of Ann: (none)             How: Adopted (Popup Event: The Little Visitor)
  Generation: 1                                  | Adopted (Adoption Services)
                                            Family role: Child
[...] Left Home 1                           Generation: 1
  Name: Eve
  Age: 19                                 [...] Random Event 1
  Sex: Female                               Popup Event: The Little Visitor     (or "Email Event: Subject: A Secret Admirer")
  Head: 3                                   Choice: A                           (an event with choices: A or B)
  Body: 4                                   Generation: 1
  What happened: Eve is going to college!
     | Left home with The Talent Scout (Popup Event)
     | Sent to Boarding School

[...] Generation 1 / New Generation 1 / Generation 2
  Name: Ann
  Age: 26
  Sex: Female
  Head: 3
  Body: 4
  How: Founder (adopted and started the family) | Founder (after the eviction) | Heir (inherited the house)
  Removed: 3 files (...) / Kept: ...    (a new family over an earlier family's files, not after Start Over)
  Generation: 1

[...] Renamed 1                (a family member renamed in the Details box; Virtual Families 2 only)
  Old name: Cid
  New name: Zed
  Age: 4
  Sex: Male
  Head: 3
  Body: 4
  Generation: 1

[...] Evict Family 1                  [...] Start Over 1
  Family members: Ann, Bob              The earlier family's history was cleared.
  Generation: 1                         Removed: 12 files (the logs, ...)
                                        Kept: the Backups folder, 2 pictures and the
                                          earlier family's Last Names file (each only when there)
                                        Not removed: 1 file (...)   (only when one was)

[...] Family Renamed 1         (written by Rename Family on the Tools tab)
  Old name: Smith
  New name: Brand New

[...] Family Moved 1           (written by Move Player Slot at the end of the moved family's newest file)
  Moved from: Save 1
  Moved to: Save 4
  Family: Smith

[2026-10-24 15:00:00] Daily changes 1    (once a game day: a family member whose health or sickness changed on its own)
  Name: Ben
  From: 2026-10-24 12:00:00      (" (arrived)" when the day began when they came)
  To: 2026-10-24 15:00:00        (" (last seen)" for someone gone: died and taken away, left home)
  Game days: 3                   (only when the save ended more than one game day: time away, a Time Warp, a time skip)
  Age: 26
  Sex: Male
  Head: 3
  Body: 4
  Health: 90 -> 80               (a line more for each feature's own record that changed it that day: before it, and after)
  Became sick: 2026-10-24 12:30:00        (or "between <time> and <time>": found after a load, in the time away)
  Recovered: 2026-10-24 14:00:00
  More sickness changes that day: 2       (beyond the first eight)
  Changed by: Everyday life
  Generation: 1

[backfilled, no date] Family Tree 1      (an existing family's first load, once: what the save's tree holds)
  Parent: Ann                    (Sex, Head, Body one step in; "    Died: yes" for a slot of -1)
  Parent (married in): Bob
  Child: Cid
  Current spouse of Ann: Bob     (the newest generation, both alive)
  Generation: 1
  Note: Recorded afterwards (from the save's Family Tree: no dates, ages, causes, twins or earlier spouses)

[backfilled, no date] Birth 7            (Repair Saves & Logs: a family member with no record of how they joined, when
  Child: Dee                              the save says it (the log was off then); each kind numbered on from its
    Sex: Female                           highest. Born: their own record names the mother; the father's name is never
    Head: 13                              kept, nor whether they were a twin or a triplet)
    Body: 14
  Mother: Ann
    Head: 3                      (as the child's own record keeps her)
    Body: 4
  Father: (unknown)
  Generation: 1
  Note: Recorded afterwards (from the save: the child's own record and the Family Tree; no date, father, twins or triplets)

[backfilled, no date] Arrived 2          (their own record names no parents: adopted; by which event is not kept)
  Name: Eli
  Sex: Male
  Head: 5
  Body: 6
  How: Adopted
  Family role: Child
  Generation: 1
  Note: Recorded afterwards (from the save: the child's own record and the Family Tree; no date or age)

[backfilled, no date] Marriage 2         (the spouse the Family Tree holds for a generation, beside the parent they
  Family member: Ann                      married)
    Sex: Female
    Head: 3
    Body: 4
  Married: Bob
    Sex: Male
    Head: 7
    Body: 8
  Generation: 1
  Note: Recorded afterwards (from the save's Family Tree: no date, ages or earlier spouses)

[backfilled, no date] Death 3            (Repair Saves & Logs: a family member the save's Family Tree shows dead,
  Name: Fay                               slot -1, with no Death record in the family's part of the log; numbered
  Sex: Female                             on from the log's highest Death record)
  Head: 9
  Body: 9
  Family role: Child             (their place in that generation's Family Tree record: Parent, Parent (married in)
  Generation: 1                   or Child; the generation is the record's)
  Note: Recorded afterwards (from the save's Family Tree: no date, age at death or cause of death)

[...] Death 4                             (a mother who died expecting: the babies lost with her, the Virtual
  Name: Ann                                Villagers patcher's line; Repair Saves & Logs adds it to an older
  Age at death: 26                         Death record the save or the log proves, before its Head line)
  Sex: Female
  Cause of death: Disease
  Nursing: yes, 2 babies (never born: lost with their mother)     ("1 baby" for one)
  Head: 3
  Body: 4
  Family role: Parent
  Generation: 1

[...] Lost before birth 1                 (right after her Death record: the Virtual Villagers patcher's record of
  Mother: Ann                              the babies, never born; Repair Saves & Logs adds it, as
    Head: 3                                "[backfilled, no date] Lost before birth <n>" with the Note below, after
    Body: 4                                an older Death record the save proves)
  Father: Ben   (or "Father: (unknown)")
    Head: 7
    Body: 8
  Babies Nursing: 2
  What happened: the mother died while nursing; never born
  Generation: 1
  Note: Recorded afterwards (from the save: her record still holds the pregnancy)     (Repair's only)

[backfilled, no date] Renamed 2          (Repair Saves & Logs: a rename the previous save or a backup proves, with no
  Old name: Cid                           record; the Details box's record, recorded afterwards;
  New name: Zed                           src/vf2_retro_renames.py)
  Age: (unknown)
  Sex: Male
  Head: 3                        (the head and body in the newer of the two copies)
  Body: 4
  Generation: 1                  (only when both copies are at the same generation)
  Note: Recorded afterwards (Cid in Backups\Backup 2026-12-01 10-00-00\Virtual Families 21.ldw, saved
        2026-12-01 09:58:12, aged 4; Zed in Virtual Families 21.ldw, saved 2026-12-06 20:14:03, aged 5: the same
        sex, head, body and parents' looks; when the name changed is not known, so the age is unknown)
```

With Fraternal Twins/Triplets, a birth whose babies are not all alike adds one line under "Born as":
`Birth type: Identical to Ann; fraternal to Bob`. Identical babies have the same sex, head, body, likes and dislikes.
When all are alike, as the original game makes them, the record is as it always was.

A Birth, Arrived or Marriage record is backfilled only for someone the family's part of the log has no such record of
(nor a Generation or Family Tree record), under any name a Renamed record links to them. Someone the save does not say it
of (a child of an earlier generation, one whose own record is gone, a spouse the game moved into the place of the one they
married), and namesakes that cannot be told apart, are listed by Check Saves & Logs and nothing is written.

A rename is backfilled only when the two copies prove it: the same sex, head, body and parents' looks under two whole
names, nobody else in either copy with that identity, the old name nobody's in the newer copy and the new name
nobody's in the older one, someone of the family under the same name in both, the older copy saved first, and no
dated record after the newer copy naming anyone by the old name (a Renamed record renames the records before it). A
`Renamed` record or a `Repaired` record's `Done: <old> -> <new>` line naming the same two names (or the old name and
a name the new one later became) means it is already written. (The Note is one line in the file.)

The records a Random Event's choice makes (a child who arrives or leaves home) follow the event's own record.
A Random Event picked with the store's **Pick an Event** (the executable's VF2PurchasePickEvent, through the game's own
FireEvent / FireEmailEvent) is followed by a `Pick an Event <n>` record (`Cost: $2000`, `Popup Event: <title>` or
`Email Event: <title>`, `Changed by: Pick an Event`, `Generation`), written by `B200History_PickedEvent`, as Virtual
Families 1's kind 9. Every Pick an Event record (this one and its `Purchase made`, `Purchase cancelled`, `Purchase
refused` and `Purchase refunded` records) ends with `Changed by: Pick an Event`, as the Virtual Villagers patcher's
Pick Island Event records do.
Virtual Families 1's Roll the Dice, Spawn Child, Adopt Outside Child, Adopt New Person and "Left the house" come from
vf1fun's Cheat Upgrades and have no Virtual Families 2 counterpart; `Renamed` has no Virtual Families 1 counterpart in
the game (Virtual Families 1's Repair Saves & Logs backfills it in the same layout).

Everything the patcher changes is recorded too (the owner, 2026-12-06: "everything is important and must be logged
for everything"), one record per action and none when nothing changed:

- **Cheat Upgrades** (the executable's VF2ApplyVisibleSpecialUpgrade, through `B200History_Cheat`): a `Cheat <n>`
  record per store row clicked: the row's name, the family member it acted on (Add Running Like) and the value it
  changed, old -> new, where the game keeps one ("Money: $120 -> $10120", "Owned: not owned -> owned",
  "Marriage candidates: Opposite sex -> Same sex", the bars of everyone at home whose bar changed). Divorce Spouse
  writes the `Divorce` record above instead. **Set Age to 18**
  writes a Values record (`B200History_Values`: age, health, happiness, energy, fed, before and after), as the Story
  page's "Set these values" does from vf2story_b200.dll. The Story page's **Owned Upgrades** writes one `Cheat`
  record per upgrade changed ("Owned Upgrades", "Food Club: not owned -> owned"), never one per purchase the Brokerage
  Account takes to be owned. The Story page's **Add children** writes Virtual Families 1's `Arrived <n>` record for
  each child it puts in the house (vf2story_b200.dll, through `B200History_Arrived`): `How: Spawn
  Child` with `Parents:` (each `Father` or `Mother` by their own sex, with `Head` and `Body`; one parent in the house
  is listed once), or `How: Adopted (Adopt Outside Child)` with no parents. A refused Add children button writes a
  `Purchase refused <n>` record (vf2story_b200.dll, through `B200History_Purchase`): `Item:` the button's English name,
  `Age typed:` the Age box as typed (`(blank)` when empty), `Price: $0`, `Charged: nothing` and `Reason:` the refusal
  in English, the one the page said. With no family loaded there is no log to write ("There is no family yet." is
  only said). Without vf2history_b200.dll, or with one that lacks these exports, nothing is written.
- **Change Sex and Gender Presentation** and **Original Looks** (vf2gender_b200.dll, vf2origlook_b200.dll) add an
  `Appearance changed <n>` record, the Virtual Villagers patcher's: `Name`, `Old head`, `Old body`, `New head`,
  `New body`, `Old sex`, `New sex`, then -- when the gender presentation changed -- Virtual Villagers'
  `Old gender presentation` / `New gender presentation` lines (`Own look` or `Other sex's look`), then `How`
  (`Change sex`, `Gender presentation on` / `off`, `Reset to original`, or Change Appearance's) and `Generation`
  (`B200History_AppearanceChanged`; `B200History_PresentationChanged` and `B200History_AppearanceChangedEx` with the
  presentation). The readers (src/vf2_sex_changes.py, as Virtual Villagers' vv_sex_changes.py) take a name whose
  `Old sex` and `New sex` differ, or one in the slot's `Data\Sex Changes\Sex Changes - Save <N>.txt`, as one person
  whichever sex a record shows: the Family Tree Maker, the Family History reader and the tree file never make two
  people of them, nor a new family of a founder whose sex changed.
- **Appearance changed is written at the next save** (the owner, #13: as the Virtual Villagers patcher, whose
  Parentage Export holds the record until the village is next saved, `native/shared/appearance_log.h` and
  `look_change_log.h`): the game keeps a new look in the save only when it saves, so the log never runs ahead of
  the save. Every `Appearance changed` record the running game makes (Change Appearance, Skin Tones' tone changes,
  Gender presentation, Change sex, Reset to original) is made at the change, with the name, age and looks as they
  were then, kept in vf2history_b200.dll's memory in order with its save slot, and written by that slot's next save
  (theGameState's Save, slots 1..5: the autosave, the quit), before that save's Daily changes record; its heading is
  dated and numbered then. A save of another slot leaves it waiting for its own. Start Over and a new family drop the
  slot's waiting records with the rest of its history; one still waiting when the game closes without saving (a
  crash) is not written, as the save never kept that look either (VV: writing at exit could hang the game's
  shutdown). Nothing new is kept on disk. Records of every other kind are written at once, as before, so a record
  made between the change and the save comes before it in the file (VV also holds those behind it), but for Evict
  Family: the leaving family's waiting records are written just before it, as they are that family's. The patcher's
  own Skin Tones window writes its records into the file directly, as before.
- **Last Names** (the game's DLL) adds a `Staff last name <n>` record (`Staff: Maid` or `Gardener`, `Name: <whole
  name>`, `Last name from: The list of last names`, `Generation`) the first time the visiting Maid or Gardener gets
  their last name, written by `B200History_StaffLastName`.
- **Last Names** (the Tools tab's window) and **Repair Saves & Logs**' "Give last names to everyone in the family
  tree" add a `Renamed <n>` record per person renamed, as the Details box's, with `How: Last Names window` or
  `How: Repair Saves & Logs (...)`, after renaming them in the earlier records (src/vf2_last_names.py); an age the
  save does not keep (someone who died) reads `(unknown)`.
- **All Children Collect Together** (the executable's VF2CollectTogetherHandOut, through `B200History_CollectTogether`):
  a `Collected Together <n>` record per drop that handed out copies: `Dropped on it` (the child the player dropped),
  `Item: collectible <number> (common|uncommon|rare)` (the game's own number for the item), `Children who got one`
  (each marked "(new in the Collection)" when that copy was the Collection's first), `Duplicates sold for: $<n>` when
  duplicates were sold, and `How: All Children Collect Together`. The game's own pickups are not logged.
- **Repair Saves & Logs** adds a `Repaired <n>` record per repair done (`What`, a `Done` line per thing it did,
  `How: Repair Saves & Logs`), after the repairs (src/vf2_log_tools.py).
- **Game Speed** adds one `Game speed changed <n>` record after a speed change (`Old speed`, `New speed`,
  `How: Game Speed window`, `Backup: <the backup folder's name>`, `Generation`) (src/vf2_game_speed.py).
- **Restore Saves** puts the logs back with the save, byte for byte, then adds one `Backup restored <n>` record to
  the log of each slot the restore changed (`Restored from: <backup>`, `Restored: Save <N>` or `the whole save
  folder`, `The saves before the restore: <the before-restore backup>`, `How: Restore Saves`, `Generation`)
  (src/vf2_save_backup.py). A Family History file that is the backup's own followed only by `Backup restored`
  records still matches that backup, so a backup just restored reads as already matching.

The Game Speed and Restore Saves records are written only when the slot already has a log (none is ever started),
with the save's `Generation` when the save can be read; a log that cannot be written is left as it is, and the change
stands.

- **A new family** (a new game, or after Start Over) and **Start Over** (the confirmed Start Over) delete
  everything in `Save <N>\` but what the Virtual Villagers Fun Patcher's Start Over keeps: a `Backups` folder (never
  entered) and every picture (`.png`, `.jpg`, `.jpeg`, `.bmp`, `.gif`, in any folder: the tree pictures in
  `Family Tree`, the exported ones in `Data\Family Tree` and the pasted ones in `Data\Family Tree\Pictures`), and the
  Last Names DLL's earlier family's record, `Data\Last Names\Virtual Families 2 Last Names - Save <N> (earlier
  family).dat` (never deleted: docs/LAST_NAMES.md), matched by that folder and that whole name only; a link is
  never followed. While that DLL's waiting file `... - Save <N> (waiting to be set aside).dat` is there (it could not
  move the record), the waiting file and the slot's own record `... - Save <N>.dat` are kept too, by every wipe, and so
  is every numbered `... - Save <N> (earlier family) <k>.dat` (the waiting lines of a family that began while the
  record still waited). The Number Names files the Last Names DLL sets aside, the earlier family's
  `Data\Number Names\Virtual Families 2 Number Names - Save <N> (earlier family).dat`, the waiting file `... (waiting
  to be set aside).dat` and the numbered `... (earlier family) <k>.dat` files, are kept by every wipe too
  (b200history.cpp KeptNumberNames; Codex on #777); after each load and
  save this DLL asks the Last Names DLL to try the move again (`B200LastNames_Retry`). Start Over first moves the family's Last Names record to that `(earlier family)` file, or to the first
  free numbered `(earlier family) <k>.dat` when one is there, never over it (as a new family does; docs/LAST_NAMES.md),
  so the family that was started over is kept as an earlier family. The Start Over record says what it
  removed and kept; the new family's log opens with
  `Start Over 1` (after a Start Over) and `Generation 1`. Its `Kept:` line (and a new family's) names everything
  kept: `the Backups folder` when `Save <N>\` has one, else `a Backups folder` when only a deeper one (such as
  `Data\Backups`) was kept, every kept picture (`1 picture`, `2 pictures`), `the earlier family's Last Names
  file`, `the set-aside Number Names file` (`files`) and `1 set-aside file of another patch` (`<k> set-aside files of
  other patches`), joined with `, ` and a last ` and `; it is left out when nothing was kept.
- **Set-aside files stay:** a file another patch set aside, never deleting it, is kept by every wipe, by its folder
  of `Save <N>\` and its whole name (any letter case): the looks' `Data\<Kind>\<Kind> - Save <N>.other-<k>.dat`
  (Original Looks, Gender Presentation, Head Look), the statistics' `Statistics\Family Statistics.previous-family-
  <stamp>-<k>.dat` (and `.txt`) and `Family Statistics.unreadable-<stamp>-<k>.dat`, and a save's unreadable file
  `Data\<Kind>\Virtual Families 2<number>.ldw.unreadable-<k>.dat` (Children, Outfits, Skin Tones, Item Slots,
  Furniture Layers, Revive). The live files still go. (From the offline laptop's `laptop2/wipeslot-keeps-aside-files`,
  374f6376, which kept the looks and statistics ones; the save's unreadable files were added here.)
- **Never through a link:** when `Save <N>` or its `Virtual Families 2 Patcher` folder is a junction or symbolic link
  (the patchers' rule: a reparse point with the name-surrogate bit; a OneDrive placeholder is not a link), the wipe is
  refused before anything is changed: nothing is deleted, Start Over sets nothing aside, `vf2history.log` names the
  folder, and the record says `The earlier family's history was not cleared.` and `Not removed: everything (...)`.
  The save folder itself may be kept elsewhere through a link; its slots still wipe. (From the offline laptop's
  `laptop2/wipeslot-refuses-junctions`, 2f7fec0f.)
- **A log that cannot be read:** when a file of the slot's Family History cannot be read whole (another program has it
  locked, a damaged drive), a Start Over in it could be missed, so a new family's wipe is refused: nothing is deleted,
  the log goes on, and the new family's `Generation` record says `Not removed: everything (the slot's Family History
  could not be read whole)`.
- **Evict Family** keeps the log: everything before the `Evict Family` record belongs to the family that left, and
  the next family's first generation is `Founder (after the eviction)`.
- **Start Over** writes its `Start Over 1` record when it happens, as the slot's only record (the game saves the
  emptied family at once: the Start Over stub calls 0x49AB50, Save(0) and Save(slot), right after Init). The slot's
  next family's log opens with that record, read from the slot's own log, so it also survives the game being closed
  before the adoption. *Superseded (2026-11-27):* the pending Start Over used to be kept in memory only, so closing
  the game before the adoption lost the record. Do not go back to that.
- A pending **Start Over** or **eviction** belongs to its own save slot. Start Over is read from that slot's log; the Family Tree's evicted flag counts only while the tree in memory is that slot's family (a load of
  the slot, its Start Over, eviction or new family). So after Start Over or Evict Family in Save 1, a family adopted
  in a slot whose save the game cannot load is that slot's new family (no `Start Over` record, not "after the
  eviction"), and Save 1's next family still opens with its `Start Over 1`.
- **Babies lost with their mother** (Death; the Virtual Villagers patcher's `cod_lost.inc` lost_line): a mother who
  dies while expecting keeps her pregnancy field (+6B18h) set, because its only write of 0 is the delivery inside the
  physiology pass (proved by runtime/tools/gen_b200_history_sites.py), and that pass runs for living family members
  only (docs/game-mechanics/spec.md section 2). So her babies are never born: her Death record says
  `  Nursing: yes, N babies (never born: lost with their mother)` (`1 baby` for one; the babies expected, +6B1Ch,
  read before the game's own ReportDeath), right after the cause of death, in the game's own word for the state
  ("Nursing", as the Conception's `Babies Nursing`), and a `Lost before birth <n>` record follows it (the Virtual
  Villagers patcher's cod_lost.inc lost_record; a difference from VV: VV writes it unnumbered in its own Births and
  Conceptions log, while VF has the one Family History log, whose headings always carry a number, so here it is
  numbered per kind as every record is): the mother's name and looks, the father as her babies' Birth
  record would name him (read before the game's own ReportDeath, or `(unknown)`), `Babies Nursing: N` and
  `What happened: the mother died while nursing; never born`. The babies get no record of their own. Repair Saves &
  Logs' "Babies lost with their mother (never born)" adds what an older Death record lacks of the two (the line
  before its `Head:` line, the record right after it, with the father of her open Conception when the log has one)
  only when the save's dead record of that name and looks still has its pregnancy field set; never twice. When only
  the log hints at it (her Conception with no Birth, Divorce or Left Home after
  it, then her Death, and no dead record of her in the save), the player is asked, as the Virtual Villagers patcher
  asks (its `plan_lost`; the owner's answer to Q47, 2026-12-14: "Ask like VV"; until then it was a NOTE and nothing
  was written): "<name> (head h, body b) was expecting N babies, and no Birth follows; <why>. Were the babies lost
  with her, never born?", with "Yes: her Death record, age A" and "Don't know (add nothing)". Yes adds the two, the
  record's note `Recorded afterwards (her Conception had no Birth, and her Death record follows it; your answer in
  Repair Saves & Logs)`, and the answer is kept in the slot's Log Decisions file, so it is not asked again; "Don't
  know" adds nothing and asks again. A dead record of hers in the save that is not expecting settles it: a NOTE,
  nothing written. Namesakes are never guessed between (the owner's Q47 follow-up: as VV): when more than one Death
  record has her name and looks, the player is asked the same question with `<why>` "more than one record with her
  name and looks says she died" and one `Yes: her Death record, age A` per record (` (another)` after the same words,
  as VV's); a namesake who died before her Conception (or younger than she was at it) is not her, and the one her
  Lost before birth record follows is hers.
- **An event's couple pregnancy** (Conception, Birth; owner items #8 and #9, in the log only): the coming Custom
  Events pregnancy effect calls `B200History_ConceptionNote(how, partner, partnerCarries)` just before its Impregnate
  call, with the carrier in ecx. For that conception only, the Conception's Father (and `B200History_ConceivingFather`,
  for Last Names) is the partner, used only when the call passes the partner's head and body (any other call is not
  the one it was told for: the whole note is forgotten and that conception is logged as any other); `how` adds a
  `How:` line. It stores these for the next call and nothing else: it can never make anybody pregnant. The
  Conception gets the Virtual Villagers patcher's notes (carried_note), word for word: `Note: Carried by <him>, who is male (named as
  the Mother; <partner> is named as the Father)`; `Note: The partner carries (<carrier> carries the babies instead of
  <named>; <carrier> is named as the Mother)`, plus `Note: <carrier>, who carries, is male` when he is. Any conception
  of a man (the game's Impregnate has no sex check) gets the first note. The Birth names the parents by their sex
  (VV's parents_follow_sex): when a man carried a woman's baby she is the Mother and he the Father, each with their
  own head and body, with VV's `Note: Carried by <him>, who is male (named as the Father; <her> is named as the
  Mother)`, which Repair Saves & Logs uses to pair his Conception with that Birth. Two of one sex, or an unknown
  partner, keep the carrier as the Mother. The save is not changed: the game stores the carrier as the babies'
  Mother (Impregnate passes the carrier's own looks as theirs, and "Joey" with the partner's looks as the father's),
  so Details still shows him as the Mother. Until the executable's mother/father swap (Custom Events host version 4)
  is built and proved live, the pregnancy effect (21) refuses a man carrying; host version 3 has no pregnancy effect
  at all (tests/test_b200_family_history.py test_step_2_cannot_make_anybody_pregnant).
- **Family role** (Death, Arrived): `Parent`, `Parent (married in)` or `Child` from the current generation's record;
  children 7 to 28 (Up to 28 Children, not in the record) are `Child` too, read from the executable's `.vf2kidt`
  table that vf2kids_b200.dll keeps; a parent of the generation before is `Grandparent`; anyone else is
  `(not in the Family Tree)`.
- **Divorce of a widowed spouse**: Divorce Spouse takes parent 2 whenever that villager lives, also after parent 1
  died with children (the game keeps parent 1 in the record with slot -1). Then nobody living is left behind, and
  the record says `Family member: (none)` with no `Current spouse` line; it never names the dead parent.
- **Remarriage**: the earlier spouse is the last one the log saw this person marry in the same generation, after the
  record that began it ("Generation" / "New Generation": from the 30th generation every one says 30, so the number
  alone cannot tell them apart); `(died)` or `(divorced)` only when the log has that spouse's Death or Divorce record
  after the marriage, in the same generation, and a Death only when it is not a child's (a son named after his father
  is never the earlier spouse; nothing guessed). A `Renamed` record after the marriage is followed for both, so someone
  renamed since is still known and the earlier spouse is named as when they left; a rename whose sex differs or whose
  age is below theirs at the marriage is a namesake child's. A short form in an older log is read as its whole name.

Same-sex marriages: Virtual Families 2 has none, but the patcher's **Allow Same-Sex Marriage** (the Cheat
Upgrades row Marriage Candidates, at Same sex or Either) marries a same-sex couple through the same accepted call of
`CFamilyTree::UpdateParents` (its only caller in every matrix variant, B200 to B203, the all-enabled one
included). Every record names each person with their own sex; there is no husband or wife word. Emulated:
two women marry, divorce and one remarries.

- **Daily changes** (the Virtual Villagers patcher's record, its `native/vvfp_cause_of_death/cod_daily.inc`; the
  owner, 2026-12-06: "everything is important and must be logged for everything in all vv and vf games"; Virtual
  Families 1's vf1logs.dll writes the same record): the slow everyday changes nothing else logs, one record per
  family member per game day, only for one whose health or sickness changed that day. The game day is the game's own
  clock, `CGameTime::Seconds` 0x468B00 on theGameTime 0x683038 (the clock the bank's daily interest and the store's
  sales count days by; the save keeps it, a Time Warp moves it), over 86,400 (VV's own `DAILY_SECONDS`,
  `cod_daily.inc` 65); the DLL reads both from
  `CVillager::SetLeftHome`'s own `mov ecx` / `call` (the `v_set_left_home` pin), so no address is added. A day ends at
  a save of the family's slot (theGameState's Save, slots 1..5: the autosave, the quit, a Start Over's): the first
  save of a new game day ends the day before, each family member's health at the start of their day against now; a
  save several game days later ends one day, with `Game days: <n>`; a save while a Random Event's dialog is open ends
  none (the next save does). While Time Controls' Choose Time Skip Amount is under way (its `Time Skip` record began
  it, or a step's `Time Warp` record says `Changed by: Choose Time Skip Amount`, as after a load resumed it, and no
  `Time Skip` record with `Ended:` has ended it) no day ends, so a whole time skip is one record; the Daily Changes
  file's header keeps that the moment it changes, so a save during the skip, or a load after a quit or a crash in
  it, never ends a day early. Sickness is any of
  the seven symptoms or two infections (CVillagerState +0x5C..+0x62, +0x80, +0x81, the state at the villager's
  +0x6AF4: what the game's cures clear), looked at after each physiology pass, with the time each change was seen; a
  change the first pass after a load finds is `between` the last save's time and then. Someone gone (died, even with
  the body still in the house -- VV's `daily_day_now` leaves out a villager whose health is 0 or less, `cod_daily.inc`
  501 --, taken away, left home, or someone else in their place) gets their record at the next save, as last seen
  alive, never with health 0; someone who
  came starts their day then, `(arrived)`. Never twice: a change a feature made and wrote in its own record is not
  the day's: a `Values changed` record's health, a `Cheat` record's (its details: the bars, the cures), a More
  Events or Custom Events record's (its `Effect` lines: health and sickness; a like, dislike or age change of a
  custom event also has its own `Values changed` record, `How: Custom Event`). The day ends where the feature found
  them and goes on from where it left them (`Health: 90 -> 85` then `Health: 50 -> 48`, and
  so on for each later one, up to seven between the first and the last); a sickness a feature
  started or ended is never written as `Became sick` or `Recovered`. A game Random Event's record has no effect
  lines, so what it did to health and sickness is the day's. Kept between sessions in
  `Patcher\Save <N>\Daily Changes.dat` (vf2history_b200.dll's own file; version 2, a version
  1 file is still read), written at
  each save before any record of it (a temporary file moved over the last, no write-through), so a quit and a load
  neither lose a day nor write one twice; a load starts again from it (an unsaved session's changes are not
  counted); Start Over and a new family delete it with the slot's folder, and Copy Player Slot and Move Player Slot
  copy and move it with the rest of that folder, as it is (it names no slot or family name). Differences from VV: Virtual Families has no skills, so only health and sickness; the record
  is numbered per kind (`Daily changes 1`) in the one Family History log, where VV writes it unnumbered in its Births
  and Conceptions log; the family member's age and sex follow the name, and the generation closes it, as every VF
  record; a time skip is one record (VV has no time skip of its own); Repair Saves & Logs adds no Daily changes
  record afterwards (VV's backfill, "Changes between saves", is of skills only: health is not in an older save's
  copy to compare). The readers keep it as it is: it changes nobody's place in the tree.

## Hooks (each proved by runtime/tools/gen_b200_history_sites.py on all 128 B200-B203 matrix executables; each emulated from its live caller in tests/b200_history_scenarios.py)

| Event | Where (B200 core) | Kind | Evidence |
|---|---|---|---|
| Conception, babies expected | `CVillager::Impregnate` 0x4BB920 | entry (6 bytes) | its two callers (theMainScene's try-for-a-baby 0x4A2425 and the plans' jmp 0x4B8570, from ProcessCurrentPlan 0x4CA5D9) push the father's head +6A80h and body +6A84h and the name "Joey"; babies expected +6B1Ch. Emulated: the real Impregnate, single / twins / triplets |
| Births | 0x4A7D05, theRealtimeManager::UpdateAll's only call of the physiology pass 0x4C4410 | call | the only delivery (0x4C4886..0x4C4A8F) and the only write of 0 to the pregnancy field are inside it. The father: the one seen at conception this session, else the record's other parent whose head and body equal the mother's +6AF0h / +6AECh (Impregnate stores the head and body it is given there), else "(unknown)". Emulated: UpdateAll's call, then the pass's own delivery code; single, twins, triplets, after a load, and with other looks |
| Deaths and causes | 0x4C4CCC (timeflow) and 0x4CAD92 (death behavior), the only calls of `CFamilyTree::ReportDeath` | calls | the cause is CVillagerState+10h, written only by SetHealth / AdjustHealth (causes -1, 0, 1, 2 in the B200 code). Emulated: the whole timeflow upkeep and the behavior's tail, with the real ReportDeath (it erases a childless spouse, and moves the spouse into parent 1 when the head dies childless) |
| Marriage, remarriage | 0x4531F3, `CFamilyTree::UpdateParents`'s only call (the dating scene's accept) | call | UpdateParents writes the one not yet in the tree into parent 2, over whoever was there. Emulated |
| Divorce | the generated Divorce Spouse block's `CVillager::DetachAll` call (0x4B9570 in the core variant) | call | the only block that zeroes the record's parent 2 after resetting the spouse; found in every variant. Emulated: the generated block from its first instruction |
| A new family, Next Generation (the heir) | 0x403A66 and 0x403A8C, CAdoptionScene::HandleMessage's Accept | calls | StartFamilyTree's other caller is theGameState::Load (a save without a tree), not logged. Emulated |
| A child joins | 0x47193A, 0x47198A (The Little Visitor 1/2), 0x48C87B (Adoption Services) | calls | the only AddOffspring callers besides Impregnate's own three (the babies), in every variant. Emulated |
| Leaving home | 0x4C4E24 (college at 17Ch), 0x48CA41 (Boarding School, through the store's jump table), 0x471F5A (The Talent Scout) | calls | SetLeftHome's only callers, in every variant. Emulated |
| Rename | 0x4AAA82 and 0x4AB1FD, theVillagerScene's calls of `CFamilyTree::ChangeName` | calls | ChangeName's only callers; the game calls it whenever the Details box closes or the selection changes, so a record only when the name changes. Emulated |
| Random Events | 0x46F403, CIslandEvents::FireEvent's only call of `ldwDialog::DoModal` | call | FireEvent is reached from FireEmailEvent (e-mail argument 1) and the public FireEvent (0, the hourly check and the store); its scan keeps only events whose IsEmailEvent (vtable +14h) equals that argument; the only CIslandEventDialog is built here and keeps the event at +50h and GetString(GetTitle()) at +54h, which DrawNoFadeScene draws (as an e-mail when +14h is true). The choice is +830h (0 A, 1 B), read when the event's vtable +10h (has choices) is true: CIslandEventDialog::HandleMessage 0x470A10 stores it from button 2 or 3 and runs ImpactGame with it on OK, inside DoModal, so a child who arrives or leaves with the event is recorded right after the event's record. Emulated: both public entries, an event of the other kind left out, the real constructor head, the real HandleMessage, and The Little Visitor and The Talent Scout run inside the dialog |
| Evict Family | 0x4A68E8, theOptionsDialog::EvictFamily's call of CFamilyTree::EvictFamily | call | logged before the household is removed. Emulated |
| Start Over | 0x4A42DF, the confirmed Start Over's call of theGameState::Init (Fix Vanilla Game Bugs; with it off, Start Over continues the game) | call | Emulated: the slot folder emptied, Backups and pictures kept, the record saying what went and stayed, the next family's log opening with `Start Over 1` |
| After a load | theGameState vtable slot 13 | vtable (chains Time Controls) | an existing family's past, once |
| Daily changes | theGameState vtable slot 14 (+38h, Save: the day's end, slots 1..5), 0x4A7D05 (the physiology pass: sickness), CGameTime::Seconds 0x468B00 on theGameTime 0x683038 (the game day: SetLeftHome 0x4C2460's own call at +0Fh) | vtable (chains Time Controls; other code of the executable's there: no Daily changes record, the log installs without it, `vf2history.log` beside the DLL says so, and Family Statistics is not planned) | emulated: one record a game day, several days at once, a time skip, the sickness times, a load, someone gone or arrived, a feature's own record left out, Start Over |

Not logged: the Community Event dialog (`CCommunityEvent::Show`, 0x4A2AD9) shows only after an online poll
answers (PollCallback); the poll's server is gone, so it is treated as not reachable (UNCONFIRMED).

## The loader

Every executable gets a dormant `.vf2hist` byte (0 as built) and one more line in the Time Controls loader
wrapper on theGame::Init's first call: after the Time Controls and Up to 28 Children DLLs, when the byte is 1, it
loads `Virtual Families 2 Patcher Files\vf2history_b200.dll` once and calls `B200History_Startup`. The DLL
installs nothing unless `vf2history.ini` says `FamilyHistory=1` and every pin resolves exactly once (all or
nothing). The exporter's post-asset toggle sets the byte and stages the DLL and the ini only while the setting
is on. **This needs a matrix rebuild** (no executable before this branch has `.vf2hist`); the exporter gives a
build without the loader no records for the setting.

## UNCONFIRMED (not shown either way)

- Nothing has run in the game: the records, the slot folder (gs+25B20h) at a new family's adoption, the words
  GetString returns at run time (the emulation answers each id from the executable's static string table).
- The loader in an executable built from this branch: written into the generator, not built or emulated
  here (tests/test_b200_family_history.py's loader tests run with VF2_HISTORY_EXE once the matrix is built).
- The physiology pass: only its delivery block runs under emulation; the dialog constructor: only its head.
- Running beside Up to 28 Children's installed hooks: proved statically (its entry jmps are wildcards in these
  pins; this DLL writes no entry it hooks), not emulated together.
- The Community Event dialog (above).
