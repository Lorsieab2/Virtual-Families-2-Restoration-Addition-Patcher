# One folder per save (owner #38): the inventory, the target layout and the routing rules

The owner asked for every file the patcher keeps about a save to sit in one folder per save, so a save's patcher
files can be found, copied or deleted together (Virtual Villagers did the same: its `docs/per-save-folders.md` and
`src/vv_save_layout.py`). This page is the Virtual Families 2 side: what is written per save today, where it goes,
what never moves, and the rules every reader and writer will follow. Each row was checked against the source; a
`file:line` names the line that builds the path or touches the file (`N\` is `runtime\native\`).

## 0. Short names

No patcher file or folder name repeats the game's, the patcher's or the kind's name. Both games use the same names
wherever they have the same file. S is save 1..5; n is the save file's number (S, and S+20 for its older copy).
The long names of the sections below stay the names a file is KNOWN by (`key`, `short` translate); sections 1 to 6
describe the two longer layouts, which are still read.

    <save>\Patcher\Save S\<Kind>.dat              the save's own file
    <save>\Patcher\Save S\<Kind> n.dat            its older copies
    <save>\Patcher\Save S\Logs\History k.txt      the logs a player reads
    <save>\Patcher\Events\Written.dat             the Custom Events written in the game (every save's)
    <save>\Backups\YYYY-MM-DD HH-MM-SS Reason     the reason in one or two words

| Old name (below `Virtual Families 2 Patcher\Save S` or `Virtual Families 2 Patcher Data`) | Short name (below `Patcher\Save S`) |
|---|---|
| `<Kind>\Virtual Families 2<n>.ldw.dat`: Children, Revive, Skin Tones, Outfits, Item Slots, Furniture Layers, Time Skip, Doublers | `<Kind>.dat`, `<Kind> n.dat` |
| `Names\Virtual Families 2<n>.ldw.txt` | `Names.txt` |
| `Custom Events\Written Events.dat` | `Patcher\Events\Written.dat` |
| `Revive\Before backfill\<date>\Virtual Families 2<n>.ldw.dat` | `Patcher\Backfill <date>\Revive n.dat` |
| `Logs\Family History\Family History <k>.txt` | `Logs\History k.txt` |
| `Logs\Family Roster\Family Roster[ <k>].txt` | `Logs\Roster[ k].txt` |
| `Logs\Reconciliation\Virtual Families 2 Reconciliation - Save <S>.txt` | `Logs\Reconciliation.txt` |
| `Daily Changes\Daily Changes.dat` | `Daily Changes.dat` |
| `Statistics\Family Statistics.txt`, `.dat`, `.previous-family-<t>-<k>`, `.unreadable-<t>-<k>` | `Statistics.txt`, `.dat`, `.previous-t-k`, `.unreadable-t-k` |
| `Data\Original Looks\Original Looks - Save <S>.dat` | `Original Looks.dat` |
| `Data\Gender Presentation\Gender Presentation - Save <S>.dat` | `Gender.dat` |
| `Data\Head Look\...`, `Data\Custom Likes\...`, `Data\Sex Changes\Sex Changes - Save <S>.txt` | `Head Look.dat`, `Custom Likes.dat`, `Sex Changes.txt` |
| `Data\Last Names\Virtual Families 2 Last Names - Save <S>.dat`; with ` (earlier family)[ <k>]`, ` (waiting to be set aside)` | `Last Names.dat`; ` (earlier family)[ k]`, ` (waiting)` |
| `Data\Number Names\Virtual Families 2 Number Names - Save <S>.dat`; the same ends | `Number Names.dat`; the same ends |
| `Data\Log Checks\Virtual Families 2 Log Decisions - Save <S>.json` | `Log Decisions.json` |
| `Data\Family Tree\Virtual Families 2 Family Tree - Save <S>.tree`; `... Family Tree Edits - Save <S>.json` | `Family Tree.tree`; `Tree Edits.json` |
| the same with ` (earlier family, kept <date>)` | `Old Tree <date>.tree`; `Old Edits <date>.json` |
| `Data\Family Tree\Pictures\...`; other exports in `Data\Family Tree` | `Pictures\...`; `Exports\...` |
| `Family Tree\Virtual Families 2 Family Tree - Save <S>[ - Page <k>]...` | `Family Tree\Tree[ - Page k]...` |

A helper file keeps its end beside its file: `.tmp`, `.new`, `.revive-tmp`, `.unreadable-k.dat`,
`.other-k.dat`, `.damagedk`. A file of neither table that is found in an older layout keeps its own name and its
folders: below `Patcher\Save S` when it was in `Save S`, else below `Patcher\Other` or `Patcher\Other Saves`.

Backups: `<date>` (Back Up Saves), `<date> Before Restore`, `Before Rename`, `Before Speed`, `Before Copy`,
`Before Move` (a slot moved), `Before Names`, `Before Tones`, `Before Repair`, `Before Tidy` (before this move);
`<date> Replaced Save S` (what a copy or a move set aside); ` 2`, ` 3`... after the date when two are made in one second;
` tmp` while one is written and ` Part` when it could not be finished. Inside a backup, files whose path would still be
too long go in `Patcher Long` (`Index.txt` names them). Every old backup name is still listed, read and restored; a
restore writes the layout the save folder uses now.

Budget (`tests/test_short_names.py`): from the save folder, every live file is at most 60 characters and every file
inside a backup at most 100.

**Where a file is.** Three places: the short one, `Virtual Families 2 Patcher\Save S\...` and `Virtual Families 2 Patcher Data\...`. One router on each side,
`src/vf2_save_layout.py` (`route`) and `runtime/native/common/save_layout.h` (`vf2_layout_place`, `vf2_layout_route`), and both always give the same place:

- The short names are IN USE in a save folder once its `Patcher` folder is there (a real folder, not a link). Only the
  patcher makes that folder. Until then every answer is what sections 1 to 6 say.
- In use: a file is read AND written at the short place, unless only a longer place has it, or a longer place's was
  written last (a tie: the short one); then it is read and written there until the patcher moves it. So a DLL never
  leaves two copies of a file, of which the stale one could come back later. DLLs never move or delete a longer one.
- A link on the way to the short place: the longer places' answer, and the writer logs it (section 5 rule 1).

**The move** (`src/vf2_short_names.py`: when a game is patched, and Move Files to Save Folders... on the Tools tab). Refused, nothing
changed, while the game runs, and while any installed copy the patcher knows that uses the same save folder has a DLL
that does not carry the marker "Virtual Families 2 per-save routing, version 2" (that DLL would not find a moved file).
Then: the whole save folder is backed up (`<date> Before Tidy`); every file is copied to its short name through a
temporary file, read back and compared; only then the old ones are deleted, each only while it still has the bytes that
were copied; a second copy in another place only when the backup holds its very bytes. Any failure puts everything
back. If it is stopped halfway, every file is still found by the rules above, and the next run goes on. A file whose
short place is behind a link stays where it is. One Run Log line a file.

The rest of this page is from before the short names: where the files are until they are moved.

**The Python side routes (step 4).** No module but the router names `Virtual Families 2 Patcher Data`: each reader and
writer asks `place` (one file: `vf2_names.names_path`, `vf2_genealogy.children_sidecar_path`,
`vf2_people_pictures.outfit_sidecar_path`, `vf2_skin_tones.sidecar_path`, `vf2_revive.sidecar_path` and `_data_at`,
`vf2_copy_slot.sidecar_path`), and the tools that need both places ask `places` / `kind_folders` / `data_kind` /
`place_like` (`vf2_copy_slot.sidecar_rekeys`, `leftovers` and `plan_copy`, `vf2_move_slot`, `vf2_delete_slot`,
`vf2_log_tools._check_sidecars`, `vf2_tree_last_names`, `vf2_save_backup.file_slot`). `older_place` (the older path
itself) is only for what never moves: the Revive backfill's "Before backfill" copies and a message's folder name.
`tests/test_save_layout.py` scans every Python source for this, and `tests/test_save_layout_callers.py` runs each kind
of caller on a file in the save's own folder. The tables' Python column names the callers (and their lines) as they
were before this step.

**The native side routes (steps 5 and 6).** No DLL but the router builds a path in `Virtual Families 2 Patcher Data`
(Custom Events, which never moves, aside): each asks `runtime/native/common/save_layout.h` (`vf2_layout_place`, or
`vf2_layout_older` and `vf2_layout_route`) and reads and writes where it answers. The callers: b200kids, b200outfits,
b200skin, b200slots and b200layers `SidecarPath`, b200revive `Paths`, b200time_time.inc `SkipFilePath`, b200names.inc
`NamesPath` and b200history.cpp `NamesPath` (a reader). A writer whose file a link kept out of the save's own folder
logs the line of section 5, rule 1, in the same words (`vf2_layout_link_note`, the paths relative to the save folder)
to its own log (`vf2kids.log` and the others; English, as all of them). Each writer asks the router for its
temporary file too (`vf2_layout_temp`, the native twin of the helper check of section 5, rule 1, `_link_at`;
`vf2_layout_helper` gives the same answer without making anything): b200kids, b200outfits, b200skin, b200slots and
b200layers (`.tmp`), b200revive (`.revive-tmp`), b200time_time.inc (`.new`) and b200names.inc (`.tmp`). It works from
the path the writer writes (never a new answer of the router: the file may have moved since) and asks one question,
what is at the temporary file's own place in the save's own folder: beside its file, except when that place is itself
a link; then the temporary file is written in the older place (its two folders made), moved over the file, and the
writer logs the line `log_written` gives for that helper (`vf2_layout_link_note`). Nothing is ever opened through the
link. A save's own place that is too long to use still has its links looked at (the file's way and a helper's own
place), so a writer logs a link there as `log_written` does (it looks at links only, whatever the length).
An unreadable file's `.unreadable-<k>.dat` is never routed and never replaces anything (no MOVEFILE_REPLACE_EXISTING);
a set-aside that fails is never silent: the DLL logs `vf2_layout_aside_note` (the file, Windows' error, its number and
words, and that the file was kept where it is), and b200revive never writes over a file it could not set aside.
A Time Skip that is over is removed
from both places (`vf2_layout_remove`). When both places have a file (rule 4), the writer rotates or sets aside only
the one the router chose; once it is gone, the other place's earlier copy is removed too (`vf2_layout_moved`, after
b200kids, b200outfits, b200skin, b200slots and b200layers `RotateSidecars` and b200revive's save), as nothing may be
written in its place (no layers, nobody left to revive): it would otherwise become the file and bring back what the
player had just cleared (Codex, #775). It is removed only when it is an ordinary file the router answers. The router answers each question with FindFirstFile on the exact path (`vf2_long_find`: what
is there, when it was written, whether it is a link); with no save's own folder of a kind its answer is the older path,
exactly as each DLL built it before. `tests/test_save_layout_native.py` compiles the header and asks it the questions of
`tests/test_save_layout.py` on real folders (the answers are the Python router's), and scans every native source for
a path built by hand. The inventory's native line numbers below are as they were before this step.

**Save folders past 260 characters.** Every DLL's file call on a save's path (the router's own, each sidecar,
backup, temporary and set-aside file, the Family History log, Daily Changes, Family Statistics, Last Names, Number
Names, the looks files, Revive, the Time Skip file and the Names file) goes through one shared header,
`N\common\long_path.h` (`vf2_long_CreateFile`, `vf2_long_MoveFileEx`, `vf2_long_DeleteFile`,
`vf2_long_GetFileAttributes`, `vf2_long_CreateDirectory`, `vf2_long_find`; `save_layout.h` includes it). A path
shorter than `VF2_LONG_FROM` (248, CreateDirectoryA's own limit) is the very ANSI call it always was, with the
same answers; a longer one is the wide call on its `\\?\` (or `\\?\UNC\`) form, converted from the ANSI code
page (CP_ACP, as the game's MakeGameStatePath made it), with the same flags (REPLACE_EXISTING, WRITE_THROUGH) and
the same link checks. The long form is made from `GetFullPathNameW`, so `.` and `..` folders and a name's trailing
dots or spaces resolve exactly as the ANSI call resolves them (a `\\?\` path is taken literally). A path that has
no long form fails with ERROR_FILENAME_EXCED_RANGE (206), as any failed write does: the old file is kept, nothing is
deleted, and a DLL with a log says why: the Windows error read right after the call that failed
(`vf2_long_write_all`), or "a short write, n of m bytes" when Windows wrote fewer bytes and set no error
(`vf2_long_write_why`). The Custom Events window's Written Events.dat goes by the same helper (`vf2_long_path_w`,
`CeLongName`). The Start Over wipe's own long form (#781, #777) is this helper's (`LongPath`, `WideAscii`). Path buffers hold any
path the router makes (`VF2_LAYOUT_CAP`, MAX_PATH + 128) or more (b200history `kHistPathCap`, family_stats.h
`kFsPathCap`, MAX_PATH + 192; b200lastnames up to MAX_PATH + 176; the looks DLLs `kLooksPathCap`, MAX_PATH + 176). `tests/test_save_layout_native.py`
fails when any native source but the helper and the test harnesses calls an ANSI file function, and every DLL
family has a deep-folder test (a save folder of 200 or more characters, its files past 260).

Every routed write goes through one of five functions, and each calls `log_written` right after its file reads back
as written (section 5, rule 1): `vf2_names.write` (the Names file), `vf2_rename_family._write_atomically` (Rename
Family, Last Names, the tree's last names and the data files re-keyed with them), `vf2_log_tools._write` (Repair Saves
& Logs), `vf2_skin_tones._write_atomically` and `vf2_revive._swap_in`. So a writer of any kind that the router sent to
the older place because of a link logs it, and a new writer that uses one of them does too. The Run Log shows those
lines (`offline_vf2_patcher_gui.RouterLines`: a line logged on another thread waits for the next Run Log line).
Copy and Move do not ask `route` for the files they write (`place_like`); they refuse a link in the way instead.
`tests/test_save_layout_callers.py` (LinkLines) runs each of the five with a link and without one.

`<save>` is the game's save folder. `<save file>` is `Virtual Families 2<n>.ldw`: n = 1..5 is slot n's save and
n + 20 its previous save (`src/vf2_save_reader.py` FAMILY_SLOTS 33, PREVIOUS_SAVE_OFFSET 34, `save_file_name`
500-502, `classify_save_file` 518-535). Virtual Families 2 keeps no per-slot settings file (no `Slot <S>.ini`;
`vf2_log_tools.py` 108-109).

## 1. Inventory: the older layout, `<save>\Virtual Families 2 Patcher Data`

One folder shared by every save; each kind has its own subfolder and each file is named after its save file.
"Numbers" says which save files have one: `S` only, or `S, S+20` (the file follows the game's previous save).

The five "sidecar" DLLs share one design: SidecarPath builds the path, the file is written as `<path>.tmp` and
moved over (MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH), a damaged or foreign file is set aside as
`<save file>.unreadable-<k>.dat`, a load reads S and then S+20, and RotateSidecars at a save deletes or sets aside
the S+20 file and moves the S file to S+20 before the new S file is written.

| Kind (folder) | Numbers | Native writer: path (literal), write, set aside, rotate | Native readers | Python readers and writers |
|---|---|---|---|---|
| `Children` | S, S+20 | `N\b200kids\b200kids.cpp` SidecarPath 735 (746), folders 760-773, WriteSidecar 822 (856, 857, 864), MoveAside 870 (878, 886), RotateSidecars 1005 (1022-1030) | AfterLoad 949 (S+20 978-979) | `vf2_genealogy` CHILDREN_FOLDER 48, `children_sidecar_path` 192, 526-528; `vf2_revive.dead_of` 437 (459); and the generic ones below |
| `Outfits` | S, S+20 | `N\b200outfits\b200outfits.cpp` 581 (592), folders 606, write 660 (680, 681, 688), aside 694 (702, 710), rotate 807 (821-829) | 747 (S+20 776) | `vf2_people_pictures` OUTFITS_FOLDER 901, `read_outfit_sidecar` 920, `outfit_sidecar_path` 958; `vf2_picture_maker.saved_items` 384 (434, without long paths); generic |
| `Skin Tones` | S, S+20 | `N\b200skin\b200skin.cpp` 2691 (2702), folders 2716, write 2776 (2800, 2801, 2808), aside 2812 (2819, 2827), rotate 2917 (2923-2930) | 2864 (S+20 2894) | `vf2_skin_tones` `sidecar_path` 344, `read_file` 396, `choose_file` 525 (528, 536), `_write_atomically` 671 (temp `.skin-<hex>.tmp` 672), `set_tones` 736 (781); `vf2_genealogy.read_skin_tones` 504; generic |
| `Item Slots` | S, S+20 | `N\b200slots\b200slots.cpp` 695 (706), folders 720, write 783 (814, 815, 822), aside 828 (835, 843), rotate 936 (947-954) | 875 (S+20 903) | `vf2_copy_slot._read_slots_sidecar` 236; generic |
| `Furniture Layers` | S, S+20 | `N\b200layers\b200layers.cpp` 595 (606), folders 620, write 706 (735, 736, 743), aside 749 (756, 764), rotate 852 (863-870) | 792 (S+20 820) | `vf2_copy_slot._read_layers_sidecar` 260; generic |
| `Doublers` | S, S+20 | `N\b200upgrades` (the Money and Food Doublers) | the same | `vf2_copy_slot` |
| `Revive` | S, S+20 | `N\b200revive\b200revive.cpp` Paths 179 (186), WriteReplace 157 (temp `.revive-tmp` 162, 164, 169), SetAside 222 (229, 237), SaveHook 390 (S and S+20 394, aside 407, S to S+20 408, aside 410, write 416) | LoadHook 373 (382, aside 383) | `vf2_revive` FOLDER 64, `sidecar_path` 122-123, `_existing` 586, `plan` 599, `_aside` 669, `_swap_in` 678 (temp 680), `backfill` 694 (aside 730; copies to `Revive\Before backfill\<date>\` 734-736, BEFORE_BACKFILL 71); generic |
| `Time Skip` | S | `N\b200time\b200time_time.inc` SkipFilePath 670 (`"\\Time Skip\\"` 681, folders 687, 689), SkipFileWrite 724 (temp `.new` 728, 738, 744), SkipSaved 751 (delete 755), SkipRestore (delete 797) | SkipFileRead 697 (698), SkipLoaded 771 | **none** (plan step 0) |
| `Names` | S | `N\b200unicode\b200names.inc` NamesPath 83 (93), MakeFolders 254, SaveSlot 265 (temp 294, 295, replace 302, 303); file `<save file>.txt` | `b200names.inc` LoadSlot 215 (219); `N\b200history\b200history.cpp` NamesPath 700 (709), LoadWhole 771 (775) | `vf2_names` PATCHER_DATA 42, FOLDER 43, `names_path` 59, `read_slot` 144, `write` 162 (temp 175, replace 182), `write_slot` 272; `vf2_copy_slot.leftovers` 517, `plan_copy` 681-703; `vf2_move_slot.slot_of_relative` 136; `vf2_rename_family.plan_changes` 313 (351); `vf2_log_tools._check_names` 623, `_rename_changes` 905 (911); `vf2_tree_last_names.give_everyone` 858 (913); `vf2_save_backup` `_NAMES_NAME` 117, `file_slot` 912 |
| `Custom Events` | **every save** | `N\b200customevents\b200customevents_writer.inc` 42 (write 391, 399; `.damaged<k>` copies near 384) | the same | none |

The generic Python readers of the sidecar kinds (`vf2_copy_slot` SIDECAR_FOLDERS 108: Children, Outfits, Revive,
Skin Tones, Item Slots, Furniture Layers): `vf2_copy_slot` `sidecar_path` 180, `read_sidecar` 195, `sidecar_rekeys`
295, `leftovers` 501-522 (`.unreadable-` 509-514), `_plan_sidecars` 620; `vf2_move_slot` `slot_files` 104-119,
`slot_of_relative` 121 (140-144); `vf2_delete_slot._discover` 124; `vf2_log_tools` `_check_sidecars` 685 (717),
`_aside` 313; `vf2_save_backup` SIDECAR_FOLDERS 121, `file_slot` 891 (910); `vf2_rename_family` `plan_sidecar_changes`
366, `sidecar_matches` 376; `vf2_game_speed.set_speed` 317 (343, 364); `vf2_tree_last_names` 434-436;
`vf2_last_names` `renamed_children_file` 625.

## 2. Inventory: already per save, `<save>\Virtual Families 2 Patcher\Save <S>`

`vf2_genealogy.slot_root` 187. Copy, Move, Delete and Back Up Saves already carry this folder whole. Every file here
is for S (1..5) only.

| File | Writer | Readers |
|---|---|---|
| `Logs\Family History\Family History <k>.txt` | `N\b200history\b200history.cpp` kSaves 833, SlotRoot 836, HistoryFile 844 (848), Append 645, WriteNow 921 | `N\b200revive\b200revive.cpp` LogFolder 581 (appends 705, never creates); `N\b200stats\family_stats.h` FsLogPath 299; `vf2_family_history.files` 136, `append_record` 340; `vf2_rename_family` 387; `vf2_reconcile` 273; `vf2_backup_details` 112; `vf2_last_names` 726; `vf2_copy_slot` 557, 574 |
| `Daily Changes\Daily Changes.dat` (and `.tmp`) | `b200history.cpp` DailyPath 1642 (1646-1647), DailyPublish 1652 (1661) | `b200history.cpp` DailyLoaded 1669 |
| `Statistics\Family Statistics.txt`, `.dat` (and `.tmp`, `.previous-family-<stamp>-<n>`, `.unreadable-<stamp>-<n>`) | `b200history.cpp` StatisticsAfterSave 2504 (SlotRoot 2507) hands the root to `N\b200stats\family_stats.h` FsPath 619-620, FsAfterSave 624 (629-631, 670-695) | `family_stats.h` FsReadFile 100; `vf2_log_tools._check_statistics` 763 |
| `Data\Original Looks\Original Looks - Save <S>.dat`, `Data\Gender Presentation\...`, `Data\Head Look\...`, `Data\Custom Likes\...` (and `.tmp`, `.other-<k>.dat`) | `N\b200looks\looks_common.h` DataPath 217 (222), WriteReplace 258, RenameAside 288 (296); kinds in `b200origlook.cpp` 23, `b200gender.cpp` 25, `b200headlook.cpp` 35 | `looks_common.h` 240; `vf2_looks_files.path` 35 (Original Looks and Gender Presentation only, KINDS 29) |
| `Data\Sex Changes\Sex Changes - Save <S>.txt` | `N\b200gender\b200gender.cpp` 216-220 | `vf2_sex_changes.path` 41-43 |
| `Data\Last Names\Virtual Families 2 Last Names - Save <S>.dat` (and `.tmp`) and **`... - Save <S> (earlier family).dat`** | `N\b200lastnames\b200lastnames.cpp` DataPath, SetAside (Waiting, KeptPath), StoreRecord 516, NewFamily 875-876 | `b200lastnames.cpp` LoadRecord 438; `vf2_last_names` `record_path` 305, `read_record` 356, `write_record` 859; `vf2_log_tools` 726, 916 |
| `Data\Family Tree\...` (the `.tree` file, the edits, the earlier family's kept copies, pasted pictures) | `vf2_family_tree.data_folder` 1548; `vf2_tree_memory.tree_file` 46; `vf2_tree_editor_tools` 1071-1073 (without long paths) | the Family Tree Maker |
| `Family Tree\...` (the page, pictures and report) | `vf2_family_tree.reports_folder` 1553 | the Family Tree Maker |
| `Logs\Reconciliation\...` | `vf2_reconcile.report_path` 552 | the same |

Start Over and a new family wipe this folder: `b200history.cpp` DeleteTree 1391-1435 (its long form, from
DeleteTree 1463-1468) and WipeSlot 1972-1984 (called by WipeForNewFamily 2465-2470 at 2487 for a new family, and at
2864 for Start Over) delete everything in it except any `Backups` folder and every picture (IsPicture 1310). Nothing in `Virtual Families 2 Patcher Data` is touched by it.

## 3. Not per save, never moved (between the two longer layouts; section 0 gives them short names too)

- `Virtual Families 20.ldw` (the settings file), `ldwLog.txt` and `ldwLog <n>.txt` (b200gamelog), the saves themselves.
- `Virtual Families 2 Patcher Data\Custom Events\Written Events.dat` (every save's).
- `Statistics`, `Daily Changes`, `Family Tree` and `Logs` stay where they are inside `Save <S>` (owner's answer).
- Every DLL's own log (`vf2kids.log` and the others), beside the DLLs in `Virtual Families 2 Patcher Files`.
- The earlier family's Last Names, `Save <S>\Data\Last Names\... - Save <S> (earlier family).dat`: promised never to
  be deleted, but it sits inside the wiped folder today (the "(earlier family)" bug fix, before step 5/6).
- The Revive backfill's copies, `Revive\Before backfill\<date>\...` (several saves' files in one folder).
- `Backups`.

## 4. The target layout

    <save>\Virtual Families 2 Patcher\Save <S>\Data\<Kind>\<today's file name>

`<Kind>` is the folder name from section 1 (`Children`, `Outfits`, `Skin Tones`, `Item Slots`, `Furniture Layers`,
`Revive`, `Time Skip`, `Names`) and the file keeps its name, the previous save's included: slot 1's
`Virtual Families 221.ldw.dat` goes to `Save 1\Data\Children\Virtual Families 221.ldw.dat`. A helper file (`.tmp`,
`.new`, `.revive-tmp`, `.unreadable-<k>.dat`) goes with its file. The path is 7 characters longer than today's.
Last Names is already there.

## 5. The routing rules (`src/vf2_save_layout.py`)

`per_save_place(old)` maps an older-layout path to its place in the save's own folder (names only, nothing is read),
or None when it does not move (section 3, or not a save's file). `route(old)` is the one place to read AND write it:

1. A new place that does not fit MAX_PATH is never used: the older one stays (see "Fits"). Nor is one with a link
   (a junction or a symbolic link) on the way from the save folder down to it, the file itself included
   (`link_in_the_way`): it is outside the save folder. A helper file's own place that is a link counts too, even
   when its file is ordinary: that helper is then written in the older place (and logged, below), while its file
   stays where it is. A reader uses the older place; a writer that builds a path in
   the save's own folder by hand asks `link_in_the_way` first, and refuses and logs it.
   A writer that asked `route` writes the older place, never through the link, and logs it (main PC, 2026-12-15):
   right after each write it calls `log_written(path)`, which logs one line when a link is why the file is in the
   older place, its paths relative to the save folder, and nothing otherwise:
   `A link (a junction or a symbolic link) was found at Virtual Families 2 Patcher\Save 3\Data\Children, so Virtual
   Families 23.ldw.dat was written in the older place, Virtual Families 2 Patcher Data\Children, instead.`
   The line goes to the logger `vf2_save_layout` (`LOG`), which the patcher's Run Log shows from step 4 on (the
   Python callers); stderr when nothing shows it. A reader logs nothing: `route` cannot tell a reader from a writer (writers ask it too), readers run at
   every check and window, so a line per read would repeat endlessly, and a reader only reads inside the save folder.
2. Only the older place has the file: the older place.
3. Only the new place has it: the new place.
4. Both have it (an older patch wrote after the move, or a backup was restored): the one written last; a tie, the new.
5. Neither has it: the new place once the save's own `Data\<Kind>` folder exists (the move made it), else the older
   place. A folder that exists but is empty therefore takes the next file.

Rule 5 differs from Virtual Villagers (which always picks the new place): here the Python side switches to the
router (step 4) before the DLLs do (steps 5 and 6), so until the player moves a kind no file may start in a place an
older DLL does not read. The same rule is how a "log" folder is routed in Virtual Villagers ("the new folder once it
exists"); Virtual Families has no logs in the older layout, so there is nothing else to route.

`both_places(old)` lists every place the file is, older first, for the readers that must see both (Copy, Move,
Delete, the checks); a new place with a link on the way is not one of them.

**Fits.** A helper file goes where its file goes, so the path checked is the file's own (`Virtual Families
221.ldw.dat` for its `.tmp`). A path fits when its length plus 32 (room for the longest helper name) is below MAX_PATH
(260), its length being the longer of its UTF-16 units (a character outside the Basic Multilingual Plane counts 2, as
Windows counts it) and its bytes in the ANSI code page (the DLLs build these paths as ANSI strings). The native router
must count the same way, so both sides always pick the same place.

## 6. Decisions (main PC, 2026-12-13)

- Approved: the shared router in every sidecar DLL, with a Virtual Families marker string (not Virtual Villagers'
  literal, which the log DLLs already contain).
- Start Over and a new family delete the moved sidecars, as Virtual Villagers does, but NEVER the "earlier" files.
- A wipe keeps the `.unreadable-<k>.dat` files too, as it keeps the "earlier" files (each DLL promises "never
  deleted"); they move with their file, so a wipe inside `Save <S>` must skip them.
- File names are kept. Statistics, Daily Changes and the Family Tree stay where they are.
- The move tool writes one Run Log line per file and one Repairs Made record per save.
- Copy leaves an in-progress Time Skip out (as it does Event Mail in Virtual Families 1) and says so in its report.

Found while checking (for the main PC):
- The "(earlier family)" Last Names file is deleted at every new family while the Family History log is on (read
  from the code, not tried in the game): b200lastnames' NewFamily (875-876) sets it aside, then b200history's
  OnGeneration (2166) wipes `Save <S>` (2181), it included.
- Nothing in Python reads or carries Head Look, and a Last Names rename does not carry Head Look or Sex Changes
  (`vf2_last_names.plan` 795-797 carries Original Looks and Gender Presentation only).
