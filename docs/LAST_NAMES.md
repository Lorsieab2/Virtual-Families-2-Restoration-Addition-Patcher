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
| A married-in spouse (CDatingScene's UpdateParents call) | a random name from the pool |
| A founder (CAdoptionScene's StartFamilyTree call; also after Evict Family) | a random name from the pool |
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

    <save folder>\Virtual Families 2 Patcher\Save <N>\Data\Last Names\Virtual Families 2 Last Names - Save <N>.dat

UTF-8 lines: `VF2 LAST NAMES v1`, then `rule<TAB>father|mother|random|village`,
`person<TAB><name><TAB><head><TAB><body><TAB>M|F<TAB>father|mother|random|list|village` (one person's own rule; their
key is name, head, body and sex: identity keys, not slots), `whole<TAB><name>` (a name that is one first name),
`used<TAB><last name>` (only ever added: the window adds every last name of the family, the DLL each one it gives).
Any other line is kept as it is. A **new family** in the slot (a new game, Start Over, after Evict Family) moves
the earlier family's record aside to `... - Save <N> (earlier family).dat` (never deleted; the DLL does it at the new
family's StartFamilyTree call, so it does not rely on the Family History DLL), and the new family starts with the
defaults. A member whose long name the save keeps as a short form cannot have a rule of their own (the game matches a
parent's rule by the name the save stores); the window greys it out and Apply refuses one. Being in the slot's own `Virtual Families 2 Patcher\Save <N>` folder, the record
goes with Back Up / Restore Saves, Copy Player Slot (the file name says the target's number), Move Player Slot and
Delete, and the Family History DLL's new-family / Start Over wipe of that folder removes it with the old family's
log (as the Virtual Villagers patcher's record goes with Start Over).

## The Last Names window (Tools tab)

The Virtual Villagers patcher's "Rename in game + logs" (Repair Saves & Logs) as a window of its own: Virtual
Families 2 has no Repair window. Pick the family; choose the family rule; each living member at home gets a row with
their own rule and their last name (a list: none, a custom name, the pool). **Suggest by the rules** fills in the
last names the rules give (a founder or spouse keeps the last name they carry, or gets a draw; a child born into the
family its parents'; an adopted child the one its adoptive parents' rules give, else the founder's last name). **Apply** keeps the rules and renames, with the game closed and after a backup
(`Backup <date> (before last names)`), each member whose name changes:

- the save: their villager record, every Family Tree record of them (name, sex, head and body), and the father's /
  mother's name fields of every villager record that name them by name and looks (the game's own "Joey" stand-in
  for every born child's father is left alone);
- every sidecar describing the save is re-keyed to it (`vf2_copy_slot.sidecar_rekeys`), and an extra child's name
  (Up to 28 Children) follows in the Children file;
- every Family History record of them: a line naming them with their sex, head and body (one step in, or beside the
  name in a record about them alone), and a line that names them by name alone (`Current spouse of`, `Earlier
  spouse`, `Family members`) only when nobody else the family knows has that name; the earlier name of a `Renamed`
  record stays history;
- the Family Tree Maker's tree file and edits (`vf2_family_tree.renamed_keys`);
- the record: each renamed person's own-rule line follows them.

Only living members at home are renamed; the dead keep their names. The game's previous save `<N+20>` is left as it
is (the game never loads it). Every file is written through a temporary file and read back; any failure puts every
file back.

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

## Not done / needs the owner

- **Adopted children** take the family's last name (the owner, 2026-12-03; it was a random one before).
- **A long name (a short form) gets no last name**, in the game or in the window: the whole name would not fit.
- **The executables need rebuilding** (the matrix): no executable before this branch has the `.vf2lnam` loader, and
  the exporter gives a build without it no Last Names records.
- **Not live tested**: every hook is proved statically and run in emulation over the real executable, never in a
  running game.
