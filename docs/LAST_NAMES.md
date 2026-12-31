# Last Names (the patch, the record and the Last Names window)

The Virtual Villagers patcher's Last Names (v1.35.101: `native/vvfp_last_names/vvfp_last_names.c`,
`src/vv_last_names.py`, `tests/test_last_name*.py`) on Virtual Families 2. The rules are in `src/vf2_last_names.py`
(the patcher) and `runtime/native/b200lastnames/b200lastnames.cpp` (the game), and the tests run each rule on both.

Virtual Families 2 has no last names of its own: a family member has one name (`CVillagerBio+10h`, char[25];
`docs/vf2-save-format.md` section 4), the game rolls a first name for every new person, and the player name
(`gs+25ABCh`) is the player's, not the family's.

## The rules (owner, 2026-11-28: "exactly like VV")

| Who | Their last name |
| --- | --- |
| A baby (a birth: Impregnate's three AddOffspring calls) | the family name, by the parents' rule (below) |
| A married-in spouse (CDatingScene's UpdateParents call) | a random name from the pool that the family has not used (the record's, the Family Tree's, the log's), while any is left; then any (as the Virtual Villagers patcher's unique last names) |
| A founder (CAdoptionScene's StartFamilyTree call; also after Evict Family) | the same: a random name from the pool, one the family has not used while any is left |
| An adopted child (The Little Visitor 1 and 2, Adoption Services) | the family's last name (the owner, 2026-12-03): the one a baby of the current generation's couple (the current Family Tree record's two parents, living or not) would get by the same rules; when that gives none (the parent the rule names has none, or no couple), the founder's last name, else the current head of the family's |
| A revived family member (Revive) | the name they died with (nothing is hooked) |
| The heir of Next Generation | their own name (a child of the family: nothing is hooked) |

- **The family rule**: From the father (the default, also with no record), From the mother, 50:50 (a fair coin for
  each child; one parent's when only one has a last name), Random from the names the family has ever used (the
  record's `used` lines, every last name in the save's Family Tree, and the parents'; none: the pool).
- **Each person's own rule** for their children: the family's, From the father, From the mother, 50:50, Random
  from the list (a fresh draw from the pool for each child), Random from the names the family has ever used. A
  person's own rule ALWAYS beats the family rule; both parents with the same: that one; disagreeing: a fair coin
  for each child picks the father's or the mother's own rule. Two living members who share name, head, body and sex
  cannot have a rule of their own.
- **An own rule follows the person when their looks change** (fixed 2026-12-08, the owner: "make sure vf follows the
  last name rules i set!!! it still inherits from the father even when its set otherwise"). A rule is kept with the
  person's name, head, body and sex, and a person's looks change while they stay the same person: a new outfit
  changes the body, a new hairstyle the head, and the Family Tree keeps the look a person had
  when it recorded them (a father's record holds the look he married with, while the window keeps his rule with the
  look he has now). The DLL found a parent's rule only when all four matched, so after any change of looks the rule
  was lost and the family's rule -- From the father unless set -- named the baby. Now (the DLL's `OwnRule`,
  `vf2_last_names.own_rule`, the same rule): the line with all four; else the lines with the person's name and sex:
  the rule they all give, else the one of those with the same head, else the one of those with the same body; none
  when they still disagree. The window shows the rule the same way and Apply keeps it with the looks the person has
  now. People who share a name and a sex and whose looks do not tell them apart share a rule line.
- **From the father / From the mother never fall back** to the other parent: a named parent with no last name gives
  none. A father the game does not know (no second parent in the record with the looks Impregnate stored on the
  mother) leaves the mother's.
- **Append only if the whole name fits**: `"<name> <last name>"` must fit 18 bytes in the save's stored form
  (`src/vf2_game_text`: a Windows-1252 letter is one byte, any other character UTF-8). 18 is what the game keeps of a
  name typed in the Details, Adoption or Dating box (`GetText(.., 13h)`); with no Unicode setting on, the stock
  Details screen cuts a longer name just by showing it (`tests/test_name_boxes.py`). A name with a space (typed with
  a last name) and a long name's short form (`...`, `src/vf2_names.py`) keep theirs.
- **The pool** (`vf2_last_names.POOL`, 151 names): the owner's list of 2026-11-28 (101 names, Humphrey first;
  Calpurnica and Campagnia as typed), then the Virtual Villagers games' own 50 last names. The DLL's copy,
  `b200lastnames_pool.h`, is generated from it (`runtime/tools/gen_b200_lastnames_sites.py`).
- The random numbers in the game are the DLL's own (xorshift32), so the game's own `rand()` is never called more or
  less often; the patcher's suggestions are seeded by the person, so they are the same each time.

## The record

    <save folder>\Patcher\Save <N>\Last Names.dat

UTF-8 lines: `VF2 LAST NAMES v1`, then `rule<TAB>father|mother|random|village`,
`person<TAB><name><TAB><head><TAB><body><TAB>M|F<TAB>father|mother|random|list|village` (one person's own rule; their
key is name, head, body and sex: identity keys, not slots), `whole<TAB><name>` (a name that is one first name),
`given<TAB><name><TAB><head><TAB><body><TAB>M|F` (the player gave this person's last name, so it is never marked wrong),
`used<TAB><last name>` (only ever added: the window adds every last name of the family, the DLL each one it gives),
`staff<TAB>maid|gardener<TAB><last name>` (the visiting Maid's and Gardener's last name, added by the DLL the first
time each visits; the first line of a role counts; the window keeps it as it is). Any other line is kept as it is.
The Maid's and Gardener's names go with the family: a new family's record starts without them, so its workers draw
new ones. A **new family** in the slot (a new game, Start Over, after Evict Family) moves
the earlier family's record aside to `... - Save <N> (earlier family).dat` (never deleted; the DLL does it at the new
family's StartFamilyTree call, so it does not rely on the Family History DLL), and the new family starts with the
defaults. An earlier family's file is never replaced by a newer one (the owner, 2026-12-17): when an
`(earlier family)` file is already there, the record goes to the first free numbered `... - Save <N> (earlier
family) <k>.dat` (k = 2, 3, ...) instead, and the move never replaces anything (b200lastnames.cpp AsideTarget).
(Before 2026-12-17 the record replaced the older `(earlier family)` file, and that older family's record was lost.) A member whose long name the save keeps as a short form cannot have a rule of their own (the game matches a
parent's rule by the name the save stores); the window greys it out and Apply refuses one. Being in the slot's own `Patcher\Save <N>` folder, the record
goes with Back Up / Restore Saves, Copy Player Slot (the file name says the target's number), Move Player Slot and
Delete. The Family History DLL's wipe of that folder for a new game in a used slot removes it with the old family's
log; Start Over moves it aside before its wipe (or, when it cannot, the wipe keeps it), and the next family's wipe
after a Start Over keeps the slot's record (below). (Written before 2026-12-15, and wrong since: "the Family History
DLL's new-family / Start Over wipe of that folder removes it with the old family's log (as the Virtual Villagers
patcher's record goes with Start Over)".)
Every wipe keeps the `(earlier family)` file, byte for byte (b200history.cpp DeleteTree, EarlierLastNames), and its
record's `Kept:` line says so. Start Over sets the record aside first, by the same rule (b200history.cpp
StartOverHook, SetAsideLastNames: the record goes to `(earlier family)`, or to the first free numbered
`(earlier family) <k>.dat` when one is there, never over it; with no record nothing is moved), so the family that
was started over is kept as an earlier family, as after a new family in a used slot; the new family's StartFamilyTree call then finds no record to move. (Written before
2026-12-15, and wrong since: "On Start Over the wipe comes first, so the family that was started over leaves no new
`(earlier family)` file: an earlier one stays." Start Over now sets the record aside before it wipes.)
A record Start Over cannot move (open in another program, its folder read-only) stays where it is, and
the wipe keeps it too (LiveLastNamesKept; the `Kept:` line counts it with the `(earlier family)` file); so does the
next family's wipe when its founder is adopted (b200history.cpp WipeForNewFamily: after a Start Over, read from the
slot's log, so also when the game was closed in between, the slot's own record is kept as it is). As
the wipe, the set-aside never goes through a link or junction: with `Data` or `Data\Last Names` one, nothing is moved.
The set-aside reaches the record by the wipe's own long-path form (`\\?\`, b200history.cpp LongPath), so a record
past MAX_PATH (260 characters) in a deep save folder is set aside like any other. Whenever the record cannot be looked
at or moved for any reason but "not there", it is kept where it is, and the Start Over record says so: "Last Names:
the family's record could not be set aside (in use by another program, Windows error 32); it was kept where it is". (Before
2026-12-17 the set-aside used the plain path: past MAX_PATH it found no record, and the long-path wipe deleted it.)

When the DLL's own set-aside at a new family's StartFamilyTree call fails (the record open in another program, or its
folder read-only; an older `(earlier family)` file no longer stops it), the earlier family's record stays where it is, byte for byte: nothing of the new family is
ever added to it and no record is started over it (b200lastnames.cpp SetAside, Waiting). The new family's
record is the waiting file beside it instead, `... - Save <N> (waiting to be set aside).dat` (the record's format,
started with just its header): its rules are the defaults, and every line of its own (the last names it uses, the
Maid's and Gardener's, a sex or look change) is written there, each one logged. The waiting file outlives the game
being closed, and the Family History DLL's wipes keep it and the record. The set-aside is tried again whenever the
record is wanted (a new family member, the Maid or the Gardener, a sex or look change) and after each load and save
(the Family History DLL calls `B200LastNames_Retry`); once the record is moved, the waiting file is moved into its
place and is the family's record. A second new family while the record still waits: the waiting lines of the family
before it are kept, never dropped, in the first free numbered file `... - Save <N> (earlier family) <k>.dat` (k = 2,
3, ...), which every wipe keeps too, and the new family starts a fresh waiting file. Only when the waiting file
itself cannot be written does the slot wait in memory alone, for as long as the game stays open, and each line that
could not be kept is logged. All of it is logged, with the file, the Windows error and what was kept, in
`vf2lastnames.log` beside the DLL. The patcher reads and writes the waiting file as the family's record while it is
there (src/vf2_last_names.py kept_path): the Last Names window says plainly that the record is waiting to be set
aside, names the files and lists the waiting lines, and Apply writes the waiting file, never the earlier family's
record. Copy, Move Player Slot and Delete take the waiting and numbered files with the slot's record (their names
say the target's number).

The same SetAside sets the earlier family's Number Names file aside while Number Duplicate Names Automatically is on
(docs/NUMBER_NAMES.md), and a failure there is handled the same way: the earlier family's file stays byte for byte and
no number of the new family is ever added to it (that would keep the new family from numbers the earlier one gave).
The new family's numbers are kept in `... Number Names - Save <N> (waiting to be set aside).dat` instead (started with
its header; vf2numbers_b200.dll is given that file, b200lastnames.cpp NumbersFile), a second new family's in a
numbered `(earlier family) <k>.dat` file, all tried again and logged as above. The slot waits from the failed
set-aside until the file is moved or gone. The Family History DLL's wipes keep the earlier family's
Number Names file, the waiting file and every numbered file (b200history.cpp KeptNumberNames; Codex on #777), and a waiting file removed by hand is written again at the
next load, save or number, never the earlier family's file. The patcher's
"Number family members who share a name automatically" reads and writes the waiting file while it is there
(src/vf2_number_names.py kept_path), as does its numbering: Repair Saves & Logs says plainly, in a "Waiting to be set
aside" box above its numbering rows, that the earlier family's Number Names file waits, names the files and lists the
waiting lines (vf2_number_names.waiting_state). Copy, Move Player Slot and Delete take the Number Names waiting and
numbered files with the slot's file, as the Last Names ones.

## The Last Names window (Tools tab)

The Virtual Villagers patcher's last-names window (Repair Saves & Logs' "Rename in game + logs", with its Random
last names) as a window of its own: Virtual Families 2 has no Repair window. Pick the family; choose the family rule.
**Everyone the family tree knows** gets a row (the owner, 2026-12-07: "everyone in the house and previous
generations ... retroactively give the entire family tree last names too"): the living at home, those who left, the
dead and the relatives only the Family Tree Maker remembers, oldest generation first, each with their age (or "died
at"), their generation and how they joined. Each row has their last name (a list: none, a custom name, the pool) and
a **Random** button; a living member at home also has their own rule for their children. Someone who cannot be given
a last name (their looks are not known, only a short form of their name is known, or the save keeps their long name
as a short form) is greyed out and listed under the rows, never skipped silently.

- **Autofill** (the owner: "if i set one last name. everyone else's autofills"; the Virtual Villagers window's
  `by_rule` / `fill` / `mine`): a box the player sets is theirs and is never filled over. Every other box whose
  parent's box changed gets the last name the rules give from the parents' names in the boxes -- the parents' own
  rules, else the family's (From the father, From the mother, 50:50); an adopted child the family's
  (`adopted_last_name`) -- and so on down the generations. A founder's or married-in spouse's box is never derived
  (a spouse is not given the founder's name); a "Random from the list" or "Random from the names the family has used"
  rule takes nothing from the parents, so it fills nothing in.
- **Every generation is connected** (the owner, 2026-12-30: "the generations aren't considered "connected" so everyone
  not in the current gen disobeys the set rules"; the Virtual Villagers patcher's `by_rule` and `with_siblings`).
  Setting a box, or picking another rule, goes over the whole family tree, living and dead, oldest generation first:
  each child's last name comes from their parents' new ones, and one the rules already allow stays. Brothers and
  sisters (the same two parents) share the name the player gives one of them, unless they have one of their own.
- **By generation** (the owner: "i would also like to pick last names per generation, 1-30", "and for every
  individual in that generation"): pick a generation (1 to 30; only the generations the family has are offered) to
  list only its people, each with their own box and Random button; **Set for the whole generation** (a name typed or
  picked, then **Set**) or **Random** (one name from the list that fits them all) sets every one of them, and their
  descendants follow by autofill. Generation 1 is the founders (no recorded parents); a child is one more than its
  parents -- **when the two parents are of different generations, one more than the higher**; someone who married in
  is their spouse's generation; an adopted child one more than the couple that adopted them; anyone the records do
  not place keeps the Family Tree's own generation (`vf2_tree_last_names.generation_numbers`).
- **Random last names...** (the Virtual Villagers patcher's `random_dialog` / `random_last_names`): **Who**: only
  people with no last name, or everyone (replacing what they have; asked again before it is used); **Families**:
  each family shares one random name (the default), or fully random per person, which does not follow the family rules.
  One name per family: a child's name is the rules', not the player's own, so it follows the next change (founders, married-in spouses and anyone whose family
  is not recorded draw one; children take a parent's by the parents' own rules, else the family's, from the parents'
  NEW names; adopted children the family's); a **Seed** (the same seed always gives the same names) and **Reroll**.
  Names come from the pool, preferring one that fits the 18 bytes a name keeps and one nobody else has. A box the
  player typed is kept. Those none fits are listed. The contradiction rule: when an earlier record (a dead person of
  the same first name and looks) gives a living person with no last name one, the player is asked (Yes: the random
  name; No: left as they are), never overridden. **Cancel** puts every box back.
- **Suggest by the rules** gives everyone, every generation, living or dead, the last name the rules give
  (`vf2_tree_last_names.by_the_rules`): a founder or spouse keeps theirs or gets one from the list, and every child
  follows their parents, also one named at random or by hand in an earlier visit. A box typed in this visit is kept.
- **Wrong last names** (the Virtual Villagers patcher's): a last name in a box that is not the one the rules give is
  marked beside it, with the one they do ("the rule gives Hopkins", "the rule gives Hopkins or Ali" under 50:50, or
  "should be Ali: a parent's own rule, From the mother, applies"), and counted under the list. **Fix wrong last names**
  puts them right, parents before children. Never marked: a name the player gave (typed, picked, random or set for a
  generation, now or in an earlier visit: the record's `given` lines), a child of a rule that draws names at random, a
  founder, a spouse, an adopted child whose couple is not recorded, and a name that does not fit. Check Saves & Logs
  lists the same people in a note, once the family has a Last Names file (`vf2_tree_last_names.wrong_last_names`,
  `check_wrong`). A rule kept for someone who has died stays in the record: it was the rule at their children's births.
- **None for all** empties every box. A row with no last name is highlighted.
- **Sort by**: as in the family tree, alphabetical (first name, then last name; II before IX), arrived at top, or age
  (oldest to youngest). Only the rows move; the choice is remembered until the patcher closes.
- **"'Ann' is a last name"**: a tick beside a name whose second word is no name of the list and nobody else's.
  Unticked, the words are one first name (a `whole` line), for the window and for vf2lastnames_b200.dll's births; the
  Family History log says so (`Last name rules changed`: `One first name: Mary Ann`).

Changed names show in **red bold** and stay editable; **nothing is written until Apply**. A living member at home is
limited to the 18 bytes a name keeps (the game's own boxes); anyone else may have a longer name, kept whole in the
Names file with its short form in the save (as Repair's "Give last names to everyone in the family tree"). **Apply**
keeps the rules and renames, with the game closed and after a backup (`<date> Before Names`), everyone
whose name changes, through `vf2_tree_last_names.give_everyone` (Repair Saves & Logs' machinery, `plan_everyone`):

- the save: every villager record of them (the dead's kept records too), every Family Tree record of them (an heir's
  child entry and parent-1 entry both, whichever look each holds), and the father's / mother's name fields of every
  villager record that name them by name and looks (the game's own "Joey" stand-in for every born child's father is
  left alone);
- every sidecar describing the save is re-keyed to it (`vf2_copy_slot.sidecar_rekeys`); the Children, Revive and Skin
  Tones files follow; the Original Looks, Gender Presentation and Head Look files follow, and so do the Sex Changes
  file's lines (each only when its new name is certain);
- every Family History record of them: a line naming them with their sex, head and body (one step in, or beside the
  name in a record about them alone), and a line that names them by name alone (`Current spouse of`, `Earlier
  spouse`, `Family members`) only when nobody else the family knows has that name; the earlier name of a `Renamed`
  record stays history. Then one `Renamed` record per person and one `Last names given` record (People, each
  `Renamed: Old -> New`, and `How: Last Names window`, or `How: Last Names window (Random last names)` when Random
  last names chose them);
- the Family Tree Maker's tree file (its memory of every member) and edits;
- the Names file (a long name's whole name) and the record: each renamed person's own-rule line follows them, every
  new last name joins the used ones.

The game's previous save `<N+20>` is left as it is (the game never loads it). Every file is written through a
temporary file and read back; any failure puts every file back.

### An heir's two Family Tree records (fixed 2026-12-07)

An heir has two Family Tree records: their entry among the children of the generation before, and the parent-1 entry
of the generation they head. The game writes the parent-1 entry with their grown-up look (in the owner's 30-generation
family, Katia's child entry has body 11 and her parent-1 entry body 53; Lola's 3 and 50), and the genealogy reads the
two as one person named by the parent-1 entry. Repair Saves & Logs' "Give last names to everyone in the family tree"
renamed only the record whose look the person's key names (the child entry), so after the repair the heir was read
with the old name again, the check still found them, and every file was put back ("After repairing, the check still
finds: Give last names to everyone in the family tree."). `vf2_tree_last_names.heir_records` now ties the two records
together and `plan_everyone` renames both (and the log lines and tree-file entries with either look).
`tests/test_random_last_names.py` repairs that family (`tests/fixtures/vf2_saves/pending_birth_slot1`) and checks
again.

## The game: vf2lastnames_b200.dll

The **Last Names** patch row (an Optional patch, on by default as the Virtual Villagers patcher's Villagers Have
Last Names; **needs no other patch**). Every executable built from this branch has a dormant `.vf2lnam` byte (0 as
built) and one more line in the Time Controls loader wrapper, right AFTER the Family History DLL: when the byte is
1 it loads `Virtual Families 2 Patcher Files\vf2lastnames_b200.dll` and calls `B200LastNames_Startup`. The DLL
installs nothing unless `vf2lastnames.ini` says `LastNames=1` and every pin resolves exactly once (all or nothing).

| The call it retargets (B200 core) | Who | What the handler does before the call |
| --- | --- | --- |
| Impregnate +188h, +23Fh, +2A9h: `CFamilyTree::AddOffspring(baby)` | a birth (twins and triplets each) | the family name by the rules; the mother is Impregnate's `this` (edi) |
| CDatingScene's `UpdateParents(esi, edi)` | the married-in spouse | a name from the pool for the one who is not parent 1 |
| CAdoptionScene's `StartFamilyTree(villager)` | the founder | a name from the pool |
| The Little Visitor 1 / 2, Adoption Services: `AddOffspring(child)` | an adopted child | the family's last name (`OnAdopted`) |

Each name is given before the game copies it anywhere, so the Family Tree, Up to 28 Children's record and every
Family History record have the whole name. The Family History DLL retargets the marriage, new-family and adoption
calls too and requires the stock targets, so it is loaded first; this DLL then accepts a call to the stock function
or to a handler outside the executable and calls whichever it found. Every pin is searched for, never found through a
call another companion may have retargeted; AddOffspring's pin skips the 5 bytes Up to 28 Children writes at its
entry. Proved by `runtime/tools/gen_b200_lastnames_sites.py` on the B200 core executable and all 32 B210 matrix
executables.

### The Maid and the Gardener (owner, 2026-12-07: "and the maid and gardener should have last names too (random)")

The On Call Maid and the Gardening Service visit as temporary villagers the family never holds:
`CVillagerManager::SpawnTempWorkersDoing(behavior)` fills villager slot 23h for the Maid (behavior 191h) and 24h for
the Gardener (192h), calling `CVillager::Init` (which rolls a first name) with esi = the slot. The DLL retargets that
one Init call (a ninth hook, installed on its own: without it the family's last names work as before). After Init
the worker gets the last name the slot's record keeps for their role, else a fresh draw from the pool (one that
fits, that the family has not used and the other worker does not have, while any is left), kept as a `staff` line
and logged once in the Family History log:

    Staff last name <n>
      Staff: Maid
      Name: Mia Calloway
      Last name from: The list of last names
      Generation: 1

The name is the game's own name field, so the label over the worker, the selected-person panel and any event or
email naming them show the whole name; the save's family is unchanged. A first name too long for the last name to fit
(18 bytes) keeps the first name alone that visit. The site is `runtime/b200_staff_sites.py`: SpawnTempWorkersDoing
whole (F8h bytes, byte for byte the desktop object's function), its seven call rel32s wildcards, found exactly once;
Init's call must reach a function that starts as Init does, or another companion's handler outside the executable.
No executable byte changes for it (no rebuild beyond the Last Names loader).

## Proved (tests)

- `tests/test_last_names.py`: the pool; names (split, numerals, whole names, the 18-byte fit counted in the stored
  form); every rule (an own rule always wins; agreement; the coin; father / mother never fall back; an unknown father;
  50:50 per child; the lists draw every fitting name, equally); the record (round trip, unknown lines kept, damaged
  lines left out, disagreeing person lines give none, `used` only grows); the family read from a real save
  fixture; the window's work on a copy of a real save (the save, the Family Tree, the parents' fields, nothing else
  changes, the Children file, the Family Tree Maker's edits, the logs with namesakes and a translated sex word, a
  refusal while the game runs, a second run, a failure part way, a short form, the own-rule line following a
  rename); Copy and Move Player Slot carry the record.
- `tests/test_tools_tab.py`: the window on the Tools tab, its suggestions by the family rule, Apply, the game
  running.
- `tests/test_b200_last_names.py`: the headers, the loader order, the exporter; with the core executable every pin;
  with Visual Studio the real DLL in unicorn: the same rules as the patcher, the plan of eight calls (also relocated),
  chaining to another companion's handler, refusing a call into the executable; and with the game's own
  AddOffspring and UpdateParents run through the handlers, babies by the rules, a spouse from the pool and an adopted
  child with the family's last name (also when the rule gives none: the founder's), with the Family Tree records holding the whole name.
- `tests/test_b200_staff_last_names.py`: the staff header, the pin (only the calls wildcarded), the site once in
  every executable given; with Visual Studio the game's own SpawnTempWorkersDoing run over the installed DLL: the Maid
  and the Gardener get different pool names the family has not used, the same on every visit, kept as `staff` lines
  the patcher reads back; a kept name is used; a first name too long for it stays alone; the five other temporary
  workers get none.

## Not done / needs the owner

- **Adopted children** take the family's last name (the owner, 2026-12-03; it was a random one before).
- **A long name (a short form) gets no last name**, in the game or in the window: the whole name would not fit.
- **The executables need rebuilding** (the matrix): no executable before this branch has the `.vf2lnam` loader, and
  the exporter gives a build without it no Last Names records.
- **Not live tested**: every hook is proved statically and run in emulation over the real executable, never in a
  running game.
