# Number Duplicate Names Automatically (`number_names_automatically`, vf2numbers_b200.dll)

A port of the Virtual Villagers Fun Patcher's "Number villagers who share a name automatically" (VV main 81623812 and
later: `src/vv_number_names.py`, `native/vvfp_number_names/vvfp_number_names.c`,
`tests/test_auto_number_names.py`), the same port as the Virtual Families 1 patcher's `NumberNamesAutomatically`. The
owner, 2026-10-20, for the Virtual Villagers patcher: numbering villagers who share a full name ("Chip Kenobi I",
"Chip Kenobi II", ...) "must be ON BY DEFAULT", done automatically "so names are numbered in the game and in every
log", and "a new namesake gets the next free number after the highest ever used for that name (including dead/gone
holders in the logs)".

For the Virtual Families patchers the owner decided, 2026-12-17, "Off by default": the patch row is off in Default
Patches, and Owner's Defaults and Select All tick it. With the row off, vf2numbers_b200.dll and vf2numbers.ini are
not installed (`vf2lastnames_b200.dll` reads a missing ini or key as off), so no baby is numbered.

## What it does

| Rule | Where |
|---|---|
| A baby named like a living family member (their name without its numeral: "Chip Kenobi II" is a Chip Kenobi) takes the next number after the highest such a family member holds, an unnumbered one counting as I | `runtime/native/b200numbers/number_names.h` NnNext |
| A number the save's Number Names file keeps for the name (a dead or gone namesake's) counts like a living one's, even with no living namesake | NnRecorded |
| Each number given is added to the file at once; Repair Saves & Logs' Number duplicate names adds every number the family tree shows once it has numbered | NnGiven; `src/vf2_number_names.py` used_after, file_after; `vf2_log_tools._kind_number_names` |
| Repair Saves & Logs never gives a number the file keeps | `vf2_number_names.pending` (taken_names) |
| The number is given right after the baby's last name, in the same Impregnate handler, before AddOffspring: the Family Tree, Up to 28 Children's record and every log see the numbered name | `runtime/native/b200lastnames/b200lastnames.cpp` Born -> NumberBorn |
| Family History is told where the baby's last name came from only after the number, so the Birth record's "Last name from:" line is kept for the numbered name | Born -> Tell (`b200history.cpp` B200History_LastNameGiven, LastNameLine) |
| Everyone else at home and living counts (active, not left home, health above 0), read from the household array the baby is in | NumberBorn |
| An earlier twin or triplet of the same conception counts too, though Impregnate keeps every baby inactive until the delivery (twins named alike: the second is numbered); no other inactive slot counts | NumberBorn, Born (Siblings) |
| The family member who already had the name keeps it until Repair Saves & Logs makes them "I" (in the save and every log, backed up first) | the Repair row |
| A name already ending in a numeral is left as it is; so is a numbered name longer than the 18 bytes a name keeps | NnNext; NumberBorn |
| The save's own setting: "auto<TAB>off" in its file keeps every baby's name (no file, or no such line: on) | NnAutoOn; `vf2_number_names.read_auto` |
| Repair Saves & Logs' "Number family members who share a name automatically" tick is that setting: on, the Number duplicate names row is held ticked while there is something to number; off, a tick the setting made is taken back and the player's stays; kept when Repair is pressed, after the save folder's backup even when it is the only change (refused while the game runs; the numbers the file keeps are kept) | `vf2_tools_gui.auto_number_tick`, `_show_repair_checklist`; `vf2_log_tools.save_number_auto`, `back_up` |

## The file

`<save folder>\Virtual Families 2 Patcher\Save <N>\Data\Number Names\Virtual Families 2 Number Names - Save <N>.dat`,
UTF-8: `VF2 NUMBER NAMES v1`, then `auto<TAB>on` or `auto<TAB>off`, then `used<TAB><name without its number><TAB><n>`
lines. It lives in the slot's patcher folder, beside the Last Names record. A file whose first line is not the header
is never replaced. A new family in the slot (StartFamilyTree) moves the earlier family's file aside to
"...Save <N> (earlier family).dat", or to the first free numbered "...Save <N> (earlier family) <k>.dat" when one is
there (an earlier family's file is never replaced: the owner, 2026-12-17), as the Last Names DLL does with its
record. When that move fails, the earlier
family's file is kept unchanged and never given a number of the new family's: the new family's numbers wait in
"...Save <N> (waiting to be set aside).dat" until it can be moved, as the Last Names record's (docs/LAST_NAMES.md).
Repair Saves & Logs shows a "Waiting to be set aside" box above its numbering rows while it waits (the files and the
waiting lines), and its numbering and setting write the waiting file, never the earlier family's.

## The DLLs

`vf2numbers_b200.dll` holds no game address and installs no hook, as the Virtual Villagers patcher's "VVFP Number
Names.dll": the DLL that names a baby, `vf2lastnames_b200.dll`, loads it from its own folder while `vf2numbers.ini`
says `[Patches] NumberNamesAutomatically=1` (the bundle installs both files only while this setting and Last Names
are on) and calls `B200Numbers_Next(file, name, living, count)`, `B200Numbers_Numeral(number, out, cap)` and
`B200Numbers_Given(file, name, number)`, with names in UTF-8 (the Last Names DLL decodes the stored form with
b200unicode_text.h). `number_names.h` is word for word the Virtual Families 1 patcher's (`native/vf1numbers`), but for
its header. No executable byte changes and no new pin: the household array's layout (stride, slots, the active,
left-home and health fields) comes from the Family History DLL's proved sites through `runtime/b200_lastnames_sites.py`,
and the array is found from the baby itself (its slot field); a baby outside the executable's image is not numbered.

## Differences from the Virtual Villagers patcher, and why

* **A patch setting of its own**, needing Last Names (the main PC, 2026-12-13). The Virtual Villagers patcher ships its
  DLL inside the Births log feature (the companion that writes the Birth record calls it); Virtual Families has no
  such Births bundle, and its rule is one feature per DLL and per setting, so the numbering is its own DLL behind its
  own setting, and the DLL that names a baby, the Last Names DLL, asks it.
* **The per-save tick is the Virtual Villagers patcher's** ("Number villagers who share a name automatically" in
  Repair Saves & Logs, here "Number family members..."): the same file line, the same hold of the Number duplicate
  names row (auto_number_tick, ported), kept after the repairs. As there, Repair with only the tick changed is a
  Repair all the same (the main PC, 2026-12-13: Virtual Families matches the Virtual Villagers patcher here): the
  save folder is backed up first, then the setting is kept, and the report and the Run Log give both. Still as before:
  Repair with nothing ticked and the tick unchanged asks to tick something (the Virtual Villagers Repair makes a
  backup and reports nothing to change).
* **Numbered at the conception**, where Virtual Families 2 names its babies (CVillager::Impregnate's AddOffspring
  calls), not at the delivery.
* **The save not known yet** (no slot): only the living count and nothing is written; the Virtual Villagers DLL also
  checks that no save of the game has its setting off.
* **Repair writes the file only when it numbers someone** (as one of the Repair's own changes, backed up and put back
  with the rest).
* **No number is ever taken out of the file**: the Virtual Villagers patcher takes one out when it takes off a number a
  looks or title change gave, which is not ported.

## Tests

* `tests/test_b200_number_names.py`: the setting row and its records, no game address in the new DLL, the Last Names
  DLL's call order, the names agreeing everywhere; with Visual Studio (VF2_VCVARS32), the native harness
  (`runtime/native/b200numbers/numbers_harness.cpp`, `build_b200numbers.bat harness`); with the B200 core executable
  (VF2_B200_CORE_EXE) as well, the REAL Last Names test DLL on the REAL executable in unicorn with vf2numbers_b200.dll
  stood in for.
* `tests/test_number_and_cut_names.py`: the file, the numbers never given twice, the Repair row writing it, the
  per-save tick (auto_number_tick, save_number_auto, the checklist holding the row and keeping the setting, and Repair with only the tick changed backing the save
  folder up first).
