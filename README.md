# Virtual Families 2 Restoration/Addition Patcher

Offline patcher and restoration/addition project for the official Windows version of *Virtual Families 2*.

Created with Codex AI in collaboration with Lorsieab2. This is a passion project dedicated to improving the *Virtual Families 2* experience. No copyright infringement is intended; please support the original game creators. :)

## Which copy of the game this supports

**This patcher targets the Windows build of *Virtual Families 2* downloaded from Last Day of Work's own website.** That is the only copy it is developed and tested against.

It has **not** been tested against the Steam release, and whether that build matches has not been established. The patcher validates the installation you point it at and refuses to proceed if it does not recognise it, so an unsupported copy should fail safely rather than be corrupted — but nothing is promised beyond the LDW build.

There is also no practical reason to get the game anywhere else: **all of LDW's PC games are free on their own website.** Download it from there and point the patcher at that installation.

## Requirements

Everything the patcher needs beyond the game itself:

| | |
| --- | --- |
| **Windows** | The patcher edits a Windows executable and ships a `.bat` launcher. There is no macOS or Linux build. |
| **Python 3.9 or newer, with `tkinter`** | Not bundled. If this PC has none, `Launch_GUI.bat` says so and offers to install Python 3.13 with winget (it asks first). To install it yourself, get it from [python.org](https://www.python.org/downloads/) and keep the **tcl/tk and IDLE** component ticked in the installer (it is on by default); the GUI will not start without it. `Launch_GUI.bat` uses the `py` launcher when it finds a Python and `python` otherwise. Developed and tested on 3.14. |
| **An official VF2 install** | The Windows build from Last Day of Work's own website, unmodified. See [Which copy of the game this supports](#which-copy-of-the-game-this-supports). |
| **Free memory (RAM)** | About 0.6 GB with HD Graphics off, 1.2 GB at 2x (up to about 3.0 GB after a long time) and 1.4 GB at 4x (up to about 1.9 GB). The patcher shows this, and what this PC has free, before it patches. The modded program is marked "large address aware" (`allow_4gb_memory`), so 64-bit Windows gives it 4 GB of addresses instead of 2 GB. |
| **About 500 MB of free disk space, plus room for backups** | The patcher writes a separate modded copy rather than editing your install: a ~110 MB vanilla folder produces a ~210 MB modded folder, and the extracted patcher bundle is another ~200 MB. That figure covers the first run only. Every later **Enable/Disable Patches** run with the vanilla folder selected rebuilds the modded folder, and first saves a complete copy of the old one (about 230 MB, measured on B196) in a new timestamped folder under `.vf2_patch_backups` inside the modded folder by default; if you set the GUI's **Backup folder** field (or `--backup-dir`) to a folder that already exists -- one picked with **Browse** always does -- each run writes a new timestamped folder inside it, and a path that does not exist yet is created and used as given. (**Corrected:** an earlier revision of this change said a Backup folder that already exists stops the run. That was the old behaviour and it made **Browse** unusable; it is fixed in the same change.) The patcher never deletes these, so each such run adds about 230 MB. To reclaim the space, delete older backup folders from wherever they were written; keep the newest if you may want to restore from it. |

**No extra Python packages are needed.** The patcher and its GUI use only the
standard library. `Launch_GUI.bat` offers one optional add-on, numpy, which makes
the Upscaling tab's picture preview bigger; answer No and it does not ask again.
`Uninstall_Python.bat` takes out the Python and numpy that the patcher installed, and only those.

Administrator rights are not required, and your game install does not have to
be writable. The patcher copies from it and writes a separate modded folder, so
an install under `C:\Program Files` is fine -- use **Save modified folders
under** in the GUI to put the output somewhere your own account can write.
Backups default to a location under that output folder.

Patching itself is offline: no step of validating, patching, or restoring
contacts the network. The one exception is the **Check for updates** link in
the GUI header, which opens the patcher's GitHub page in your browser when you
click it.

**If a release carries more than one archive, take the highest revision.**
B196 carries a single archive, `VF2-B196-Release.zip`, so there is nothing to
choose between. B180 had two -- `VF2-B180-Release.zip` and
`VF2-B180-Release-r2.zip` -- and the rule was to take **r2**. They differ in exactly two files -- `manifest.json` and
`Transparency Log.txt` -- because one setting's description overstated what
it installs; all 32 executables are byte-identical between them. The
original is kept attached rather than replaced so anyone who already
downloaded it can still verify what they have.

If your antivirus quarantines the patcher or the patched executable, do not
simply override it. Confirm first that you downloaded the ZIP from this
project's own releases page, and where the release notes publish a SHA-256 for
the asset, compare it. Pass the **exact filename you downloaded** -- if you
took r2, that is the r2 name, and hashing the other archive will not match:

```
certutil -hashfile VF2-B196-Release.zip SHA256
```

If it matches the published value, you have the file that was released, and a
warning about a modified game binary is expected -- you can then restore it and
exclude the modded output folder. If it does not match, or the release you are
using does not publish one, leave the file quarantined and ask on the issue
tracker: a modified executable is also exactly what a real infection looks
like, and that is not a judgement to make from the warning alone.

### If the window looks frozen

It is probably working. Before writing anything, the patcher verifies every
file it is going to patch -- thousands of records on a full release -- and that
pass takes a while with little appearing on screen. Give it a minute before
assuming it has hung.

## Download

The [releases page](https://github.com/Lorsieab2/Virtual-Families-2-Restoration-Addition-Patcher/releases) carries two different kinds of asset, and only one of them is the patcher:

- **`VF2-B<version>-Release.zip` is the patcher.** This is what you want. It contains `Launch_GUI.bat` and the manifest the GUI reads, and you point it at your own VF2 installation. Take the newest one.
- **A `-r2` suffix means a corrected re-pack of that same release.** B180 carries both `VF2-B180-Release.zip` and `VF2-B180-Release-r2.zip`. Take the `-r2` one: it is the same build with one setting description corrected, and it is the same 32 executables byte for byte as the original -- only two of the archive's 7,459 members differ. The original stays attached because release assets are never deleted here, so the version people already downloaded remains available and verifiable.
- **`VF2-B<version>-Playtest-All-Enabled.zip` is not a patcher.** It is a complete pre-patched game folder built for testing a specific change. There is no GUI and nothing to configure. A playtest build has no patcher step, so it bakes in what the patcher would otherwise apply: the mobile sound assets (all 67 staged, and the four hardcoded `.wav` sound routes rewritten to `.ogg`), plus the two experimental rule changes (Allow Older Pregnancies, Older Villager Mortality Curve). (**Corrected 2026-09-29:** this used to call those two "default-off in the GUI"; the B196 manifest ships both with `default: true` and the GUI ticks them.) The patcher bundle instead keeps the stock `.wav` routes in its executables and rewrites them only when you tick **Use mobile sound assets**, which is what keeps that setting reversible. A playtest artifact may be marked "Latest" while the newest patcher bundle is an earlier version, so check the filename rather than the Latest badge.

Release ZIPs and compiled game payloads are intentionally not committed to the source tree.

Vanilla *Virtual Families 2* saves are compatible with the modded version. The patcher creates a separate modded game folder by default and does not overwrite the selected vanilla installation.

Note that VF2 derives its save folder from the executable's own filename: saves live in `Documents\LDW\<exe name>\`, where `<exe name>` is the executable's filename up to its FIRST dot, as the game cuts it: `VF2 v1.2 Test.exe` saves in `Documents\LDW\VF2 v1\`. (This line said "with its extension removed" before; that was wrong for a name with more than one dot.) A modded or playtest EXE with a different filename therefore starts with its own empty save folder rather than continuing an existing family.

## What the patcher does

- Validates a user-selected official VF2 installation before changing files.
- Applies only the patches selected in the manifest-driven GUI.
- Creates or refreshes a clearly named modded copy of the game.
- Supports dry-run validation, backups, restore, and machine-readable logs.
- Uses offline file patching; it does not inject into a running process.

### Patches tab and Tools tab

The window has two tabs. **Patches** is patch selection and the Dry Run / Enable-Disable / Restore Backup
actions, as before. **Tools** holds the tools below. Every list in the tools' windows (backups, families, slots, the How to Use
topics) has a vertical and a sideways scroll bar, each shown only while the list is taller or wider than its box (the
Virtual Villagers Fun Patcher's lists; the owner, 2026-11-11: scroll bars everywhere; `src/vf2_scrollbars.py`).

- **Back Up Saves...** lists every `Documents\LDW\Virtual Families 2...` save folder (the patcher's own
  `- Modded` folders are ticked, the stock and copied folders are listed unticked) and copies each ticked one
  into `<save folder>\Backups\<date and time>`. The copy takes everything in the folder except
  `Backups`: the game's `Virtual Families 2<N>.ldw` saves and their `- Copy` files, `ldwLog.txt`, and the
  patcher's own `Virtual Families 2 Patcher Data` folder (the Children sidecar and any other file a patch keeps
  beside a save). A running game is paused for the copy and resumed; every file is verified by size and
  SHA-256, file times are kept, an existing backup is never written into, and a failed copy is set aside as
  `... INCOMPLETE` and never offered. Game speed is set to Paused in the backup's family saves
  (`Virtual Families 2<1-5>.ldw`; the copies only, your own saves are unchanged), so a restored backup opens
  paused and never catches up on the time since it was made. Only a family at Normal is paused; a save at
  another speed, one that cannot be read, and the previous saves `<N+20>` are copied exactly as they are. A
  backup's Children and Outfits files that matched a family save are re-keyed to its paused copy (as Copy Player
  Slot re-keys a copy's), so a restored backup keeps every extra child, those who left home or died included,
  and its outfit pictures; one that did not match is copied exactly as it is. A file whose place in the backup
  would be 260 characters or more (a deep save folder) is kept under a short name in the backup's
  `Long Paths (Fun Patcher)` folder, its own place named in `Long Paths Index.txt` (the Virtual Villagers Fun
  Patcher's rule); Restore Saves puts it back at its own place, and every tool that reads a backup finds it there.
  Back up before Start Over: with the
  Family History log on, Start Over wipes everything the patcher kept for that save slot, in
  `Patcher\Save <N>`: its logs, statistics, data (the Last Names rules and the looks too) and its
  Family Tree files (the tree file, page and report). It keeps the slot's Backups folder, the before-repair backups
  (in the save folder's Backups), every picture (the tree pictures, exported and pasted ones too) and the Last Names
  record of the family it started over, set aside first as `Last Names (earlier family).dat`.
- **Restore Saves...** lists the backups, newest first, and restores the whole save folder or one family slot
  (its save, the previous save at slot + 20, their Children and Outfits files, and its
  `Patcher\Save <N>` folder with the Family History log and Family Tree files, so they all
  go back together; no other slot's file is touched). It refuses while the game runs,
  shows exactly which files will be replaced, added and removed, restores only after the player says yes, and
  first backs up the current saves as `<date> Before Restore`, so a restore can be undone. It rolls
  back if a file fails. **Delete Backup...** removes one backup.
- **Backups...** (Tools tab, beside Check Saves & Logs, as the Virtual Villagers Fun Patcher's Backups... button)
  and **Details...** (in Restore Saves, for the backup chosen there, and under each backup Back Up Saves made): the
  Backups window, as the Virtual Villagers Fun Patcher's and the Virtual Families 1 patcher's. Backups... opens at the
  first save folder found and its newest backup. Pick the save
  folder; its backups are listed newest first, each with its date and time, the name in each slot, its file count
  and size. Choose one to see its folder, size, the save slots it holds and whether the game's own log is in it,
  and for each family save: the player name the slot is shown under (the whole name, from the backup's Names
  file), the slot menu's name when it differs, the family members (living, at home and away from home; anyone who
  died whose body is still in the house; babies on the way), the generation, money, food, the game speed (or
  Paused), the family's game clock, when the family began, **last played** (the save's own time, when the game
  wrote it), **last saved** (the save file's own time), **real hours played** (the Virtual Villagers patcher's Real
  Hours Played: the real time from when the family began to when the save was written, time the game was closed
  included; the game's own "real game hours" statistic as it stood at that save, read from the save, as Family
  Statistics has no such row, and left out when either time is unknown) and the patcher logs kept for that save. The values are
  read by the same code as Game Mechanics, Game Speed and Restore Saves. A value that cannot be read says
  "unknown", never a guess, and a save that cannot be read says why while the rest of the backup is still shown.
  The window only reads: no save, backup or setting is changed. Code: `src/vf2_backup_details.py`,
  `src/vf2_backup_details_window.py`.
- **Copy Player Slot...** copies one family into an empty save slot of the same save folder under a new name
  (`src/vf2_copy_slot.py`; tests: `tests/test_copy_slot.py`). It copies every file kept for the slot: the save,
  the game's previous save at slot + 20, the Up to 28 Children and outfit pictures sidecars
  (`Patcher\Save <N>\Children.dat` and `Outfits.dat`; and the Revive, Skin
  Tones, Item Slots, Furniture Layers and Doublers files the same way), and
  `Patcher\Save <N>` (the Family History log and the Family Tree Maker's tree file and edits;
  not its pictures, which it makes again, nor the reconciliation report in `Logs\Reconciliation`, written again
  when a family window shows the slot; the Run Log says it was left out). Not copied either: Choose Time Skip
  Amount's time skip under way (`Patcher\Save <N>\Time Skip[ <n>].dat`), which goes on in the
  source slot while the copy starts with none, so it is never lived or paid for twice (one the DLL cannot read is
  left out too); the message and the Run Log name each file left out. The new name is written where Rename Family writes it, in the copied
  save and the slot menu, and the settings file marks the slot in use. Each Children and Outfits sidecar is
  re-keyed to the copied save's FNV-1a hash and size (one for another save is copied unchanged, a damaged one is
  not copied), the log's `Family: <name> (Save <N>)` lines say the new save number and a `Family Renamed` record
  notes the name, and `.tree` files get the new slot and name. It asks first (No is the default; Return and
  Escape answer No) and refuses while the game runs. A slot with no save file is empty, whatever the settings'
  player list says (the game rebuilds that list from the saves at every start); a slot that holds another family
  is replaced only after a warning naming it. The target's own files (a replaced family's, or a deleted family's
  leftovers) are moved into `Backups\<date> Replaced Save <N>`, never deleted. It backs up first as `<date> Before Copy`, writes
  every file through a temporary file, reads everything back and puts the folder back as it was if anything fails.
  No other slot is touched. No live test.
  Its **Move** choice (`src/vf2_move_slot.py`) moves the family itself to another slot, every file of its slot
  (the Time Skip file too, so a time skip under way goes on there; Delete sends it to the Recycle Bin with the slot)
  renamed for the target (but the reconciliation report, which goes to the Recycle Bin after the move and is
  logged), and the newest Family
  History file gets one `Family Moved` record (`Moved from: Save
  <S>`, `Moved to: Save <T>`, `Family: <name>`; a slot with no log gets none).
- **Rename Family...** changes the name a family slot is shown under. Virtual Families 2 has no family
  surname: the slot is shown under the player name typed when it was started (main menu `Player:`, Change
  Player, the daily email). The tool writes that name (gs+0x25ABC) in the slot's save, its entry in the slot
  menu (`Virtual Families 20.ldw`) and the previous save at slot + 20 when it still holds the old name. The
  rule is the one name limit (`docs/UNICODE_TEXT.md`): up to 1,200 bytes as stored (no separate character cap), never empty or
  only spaces, never `NEW PLAYER` (the game's text for an empty slot). A name longer than the save's 19 bytes is
  written as its short form (its start + `...`) and the whole name goes into the slot's Names file
  (`Patcher\Save <N>\Names.txt`), which the game shows with either Unicode setting on; the window says so. It refuses while the game runs, backs up first as
  `<date> Before Rename`, reads every file back and puts everything back if one fails. The slot's
  Children and Outfits files that matched the renamed saves are re-keyed to them (as Copy Player Slot re-keys a
  copy's), so the game keeps every extra child (7 to 28) and the outfit pictures on the next load; one that did
  not match is left as it is. A family with a Family History log gets one `Family Renamed` record in its newest
  file (old name, new name). Evidence with exe addresses: `docs/vf2-save-format.md` section 11. Code:
  `src/vf2_rename_family.py`; tests: `tests/test_rename_family.py`.
- **Save Folder...** (Tools tab; Custom Save Folder, the same approach as the Virtual Villagers patcher's and the
  Virtual Families 1 patcher's; the owner, 2026-12-11: "all patchers MUST use the SAME APPROACH!") - where one patched
  copy saves: Documents (the default) or a folder the player picks, which stands in for Documents (the game makes
  `LDW\<game name>` inside it). The choice is the copy's own `Virtual Families 2 Patcher Files\VF2 Save Folder.txt`
  (`version=1` / `folder=<root>`), written only by the Save Folder window; patching again keeps it byte for byte.
  `VF2 Save Folder.dll` is the Virtual Villagers patcher's companion copied byte for byte
  (`runtime/native/vvfp_save_folder`, pinned in `data/save_folder_source.json`; built by
  `runtime/native/build_save_folder.bat`) and ships with every patch. Every executable's theGame::Init wrapper
  loads it first of all the companion DLLs, only when the choice file is there, and calls `VvfpStartup(0, 0)`; it
  makes the folder stand in for Documents in every Documents lookup of the process. Switching copies everything and
  checks every file; the originals stay. A folder the game cannot use or write to when it starts means Documents for
  that session, with one notice in the copy's language; a later switch to another folder is refused while those saves
  in Documents are newer (compared file by file; when each folder holds something newer, the window lists the files and
  asks), so none is left behind unseen, and a folder that cannot be read stops the switch. Code: `src/vf2_save_folder.py`, `src/vf2_save_folder_window.py`,
  `runtime/native/common/save_folder.h`. **Needs the executables rebuilt.** Tests: `tests/test_vf2_save_folder.py`,
  `tests/test_save_folder_companion.py`, `tests/test_save_folder_catch_up.py`.
- **Write Family Roster...** (Tools tab, beside Save Folder...; also the Family Tree Maker's Tools > Write Family
  Roster; the owner's #40, the Virtual Villagers patcher's Village Population roster, as the Virtual Families 1
  patcher's) - writes, only when asked, one text file listing the family members living at home in the chosen save:
  `Patcher\Save <N>\Logs\Roster.txt` (UTF-8, Windows line ends; more than
  256 people go on in `Family Roster 2.txt` and so on, and higher-numbered files a larger family left are deleted).
  Only the living, as the Virtual Villagers roster (its `living_villager`): the dead, those who left home (college,
  Boarding School, The Talent Scout) or the house (Divorce Spouse) and babies not yet born are left out; they stay in
  the logs and on the family tree. Each block: name, generation, age, sex, head and body, skin tone, career,
  expecting, likes and dislikes, each spouse and both parents with their head and body, and revived (the Family
  History log's `Revived` record, or the older `Arrived` one). The Virtual
  Villagers fields Virtual Families 2 has no counterpart for (custom title, special villager, mask, faction, the
  father of a carried child, skills) are left out. Every file is written to a `.tmp`, flushed and moved over the old
  one, so a failed write leaves the old roster as it was; the save and the other logs are only read; each write is
  a Run Log line. Start Over clears the slot's logs, this roster too. Code: `src/vf2_family_roster.py`; tests:
  `tests/test_family_roster.py` (a golden file of the ten-generation fixture).
- **The read-only reconciliation** (the Virtual Villagers patcher's `vv_reconcile.py`, as the Virtual Families 1
  patcher's `vf1_reconcile.py`): every window that picks a family (Check / Repair Saves & Logs, Rename Family,
  Copy / Move / Delete Player Slot, Last Names, Skin Tones, Game Speed, the Family Tree Maker) runs it on a worker
  thread when a family is chosen and shows one line, such as "Reconciliation (read-only): nothing lost, no
  contradiction (6 family members followed).". It follows every family member through the save, the previous
  save (slot + 20; never the patcher's Backups), the save's Family Tree and the Family History log by who they are (sex, head, body, parents'
  looks; namesakes told apart by their looks) and lists each contradiction (someone gone with no Death, Left Home
  or Divorce record, a rename or a sex change with no record, a Family History file missing from the run, records
  dated after the save) as a question, with the Virtual Villagers patcher's question ids and choices. The report is
  `Patcher\Save <N>\Logs\Reconciliation.txt`
  (Copy / Move / Delete only read; Copy and Move leave it out). The modules are `src/vf2_reconcile.py` and
  `src/vf2_reconcile_view.py`, tested in `tests/test_reconcile.py`.
- **Asking the player, and Answered questions** (the Virtual Villagers patcher's Repair Saves & Logs questions and
  `vv_answered_questions.py`, as the Virtual Families 1 patcher's `vf1_answered_questions.py`): Repair Saves &
  Logs' checklist asks the reconciliation's questions (**Answer the questions...**: each with its choices and
  "Don't know (leave it)", chosen until another is picked). When Repair is pressed, any answer other than "Don't
  know" is kept in `Patcher\Save <N>\Log Decisions.json` (the Virtual Villagers patcher's Log Decisions format, kind `reconcile`) and the question is not asked
  again: the reconciliation shows it as a note, "You answered: ...". **Answered questions...** lists every answer
  kept, newest first, with its date and whether it matches a question now; an answer may be changed or cleared
  (asked again). One answer is carried out as the Virtual Villagers patcher carries it out (the owner's answer to
  Q59, 2026-12-14; its `vv_log_tools.approve_repair` and `vv_reconcile.remember` / `give_names_back`): "<the
  record's name> is right (give the name back)" to a rename question. It uses the one backup the Repair made first
  ("Before Repair") and makes no other: one backup per Repair, as in Virtual Villagers. Then a living family member at home gets the name back in the save, the data files
  matched to it, every Family History line naming them with their looks (and one `Renamed` record, How "Repair
  Saves & Logs (your answer: the name given back)"), the Family Tree Maker's files, the Names file and the Last
  Names file (the Last Names machinery, `vf2_tree_last_names.give_names`). Someone who is not a living family
  member at home gets it in the Family History log, never a Death or Left Home record, and in the save only as the
  father's or mother's name (bio +0x34 / +0x4E, char[25]; `docs/vf2-save-format.md`) in each living child's record
  at home, and as the father a living mother at home is expecting by (bio +0x7C, char[24]; VV's "expecting"
  field), that names them by name and looks, the data files re-matched to the save; their own records are untouched
  (VV's renames with `dead=False`: its `src/vv_last_names.py` rewrites every living villager's parent and
  expecting-father names that name the renamed person; the owner's answer to Q59, "Match VV";
  `vf2_tree_last_names.give_names_in_logs`). Its `Renamed` record has an "In the save" line per field changed and
  How "... in the logs and as a parent's name in the save: not a living family member at home" ("... in the logs
  only: ..." when no field named them); the Run Log lists the fields too. Only then is every answer kept, each name
  given back with it as an `answered_alias` entry (VV's Log Decisions alias kind), so an answer follows the family
  member it renamed; a file without the kind reads as before. A rename that fails (the backup failing, a file that
  changed) changes nothing and keeps no answer: every question is asked again. Every other answer leaves the save
  and its previous save as they are, with no backup. Every answer kept, changed or cleared is written in the Family
  History log's `Repaired` record ("Checked: ...", one "Answered: <question> -- <answer>" line each, "How: Repair
  Saves & Logs", the backup when one was made; VV writes them in its Repairs log), so the answers are kept only
  while the game is closed. The Run Log lists every name given back, every file changed, the backup and every answer
  kept, changed or cleared. (Until 2026-12-14 this said: "Answering writes only that file (no backup is needed: the
  save, its previous save and every log are left as they are; an answer such as "give the name back" is kept, not
  carried out)".) The module is `src/vf2_answered_questions.py`, tested in `tests/test_answered_questions.py` and
  `tests/test_name_answers.py`.
  The checklist's **Babies lost with their mother** row asks one question of its own beside them, as the Virtual
  Villagers patcher's `plan_lost` does (the owner's answer to Q47, 2026-12-14: "Ask like VV"): when only the Family
  History log hints that a mother died expecting (her Conception with no Birth, then her Death, and no record of her
  in the save), or when more than one Death record has her name and looks (one "Yes" per record, as VV asks),
  "Yes: her Death record" adds the Nursing line and the Lost before birth record (backup first, noted
  as your answer) and then keeps the answer in the same file, so it is not asked again; "Don't know (add nothing)"
  adds nothing and asks again (`vf2_log_tools.LostQuestion`; tests: `tests/test_repair_backfills.py`).
- **Check Saves & Logs...** and **Repair Saves & Logs...** are the Virtual Villagers patcher's two log tools, ported
  through the Virtual Families 1 patcher (`src/vf2_log_tools.py`; tests: `tests/test_log_tools.py`). Check only reads:
  for one family it marks each file OK, WRONG, NOTE or UNCHECKED against the save (the save and its previous save at
  slot + 20, the slot menu's name, the Family History log, the Names and Last Names files, the Up to 28 Children,
  outfit pictures, Revive and Skin Tones files, Family Statistics and `ldwLog.txt`). Repair offers only what is safe,
  as a checklist: end cut-off Family History records, set damaged data files aside (moved beside themselves, as their
  DLLs do), restore whole names the Names file lost when the log proves exactly one, and reset values outside the
  range the game's own setter keeps (health, energy, happiness, hunger, "Wants kids?"; happiness, hunger and "Wants
  kids?" only at the low end, because the docs do not establish the high end and a real save holds Wants kids 100).
  It refuses while the game runs, backs up first as `<date> Before Repair`, and puts every file back if one
  fails. Not copied from Virtual Villagers: heathens, masks, skills, totems, graves, Esteemed Elders and its questions
  to the player; not from Virtual Families 1: the N+40 copy and `Slot <N>.ini` (Virtual Families 2 has neither).
  Its kinds are a registry (`vf2_log_tools.KINDS`: id, label, check, default tick, addition), so a new kind of check
  drops in. Under "Add what older records lack" (the Virtual Villagers patcher's retroactive additions; the owner,
  2026-12-04) is **Give last names to everyone in the family tree**, unticked by default
  (`src/vf2_tree_last_names.py`; tests: `tests/test_tree_last_names.py`). Everyone the family tree knows, alive or
  dead, whose name has one word gets the last name the Last Names rules give: a founder or a married-in spouse one
  drawn from the list (seeded by the family and the person, so Check and Repair offer the same names); a child a
  parent's by the family's rule (from the father by default); an adopted child the family's. A name with a last name
  stays. The new names go into the save (records, Family Tree, parents' names; the previous save at slot + 20 is left
  as the Last Names window leaves it), the Up to 28 Children (every state), Revive and Skin Tones files, the Family
  History log, the Family Tree Maker's tree and edits files, the Names file (a long name's whole name; the save keeps
  its short form), the Last Names file and, once Original Looks (`vf2_looks_files`, PR #592) is in, its files (`carry_renames`). Anyone whose looks are not known, whose family the save does not record,
  or whose name would not fit is left as they are and listed. The close-time check never asks about it.
  Two more additions, each ticked when it finds something (the Virtual Villagers patcher's missing Death records and
  the revival backfill it runs inside Repair; the owner, 2026-12-06: every death is logged): **Add death records of
  family members the Family Tree shows dead with none written** adds a `[backfilled, no date] Death <n>` record (name,
  sex, head, body, family role and generation from the save's Family Tree, marked "Recorded afterwards";
  `docs/FAMILY_HISTORY.md`) for each one the save proves dead with no Death record, never guessing between namesakes;
  **Add revive records of family members who died with none made** runs Add Earlier Deaths to Revive's planning
  (`vf2_revive.plan` / `settle`) for this family's two saves only (Check says "N who died have no Revive record"); the
  separate tool still covers every folder and its backups. The checklist always opens: every kind is a row with its
  count ("Add ...: N decided", "...: N found"), a row with nothing to do is disabled with a gray note, a row shows at
  most 8 lines then "... and N more" and **Show the list...**, and **Backups...** (the Backups window) and **Game
  speed...** (the Game Speed window, at this family) are rows too. Tests: `tests/test_repair_backfills.py`.
  **Add birth, arrival and marriage records of family members with none written** (ticked when found): someone born,
  adopted or married in while the Family History log was off gets a `[backfilled, no date]` Birth, Arrived or Marriage
  record, when the save says which it was (a child's own record: the mother's name, or no parents; the Family Tree's
  spouse), marked "Recorded afterwards" with no date, age or father (`docs/FAMILY_HISTORY.md`). Anyone the save does not
  say it of, and namesakes that cannot be told apart, are listed in Check Saves & Logs, never guessed
  (`vf2_missing_joins`). Tests: `tests/test_missing_joins.py`.
  **Add renamed records for family members renamed between two saves with none written** (ticked when found; the
  Virtual Villagers patcher's retro "Name changed" records, `vv_log_retro_records.plan_renames`): a family member the
  previous save (`<N+20>`) or a backup holds under another whole name, with the same sex, head, body and parents' looks
  and nobody else in either copy it could be, gets a `[backfilled, no date] Renamed <n>` record in the Details box's
  layout (old and new name, the age "(unknown)", and a Note naming the two copies; `docs/FAMILY_HISTORY.md`), one per
  change of name, oldest first. A rename a `Renamed` or `Repaired` record already names is never added again; saves
  and backups are only read (`src/vf2_retro_renames.py`). Tests: `tests/test_retro_renames.py`.
  Two more rows rename family members, each ticked when it finds something (the Virtual Villagers patcher's
  `vv_cut_names.py` and `vv_number_names.py`): **Restore names the Details screen cut short** gives a living family
  member whose name the original game's Details screen cut ("Bartholomew Christopher" became "Bartholomew") the whole
  name the Family History log keeps for the same head, body and sex, when the save's name is exactly what the stock
  screen leaves of it (the start the stock Segoe32Bold draws within its 147-pixel box, at most 18 bytes) and nothing
  else could be them (`src/vf2_cut_names.py`); **Number duplicate names (Soda I, Soda II...), in the game and the
  logs** numbers everyone the family tree knows who shares a name, the dead too, oldest first, as the Family Tree
  Maker numbers its picture (`src/vf2_number_names.py`). Two of one name with the same looks and sex, and records
  with no looks, are left as they are and listed. Both go everywhere the last names go
  (`vf2_tree_last_names.plan_everyone`: the save, the Children, outfit pictures, Revive and Skin Tones files re-matched
  to the new save, the Family History log, the Family Tree Maker's files, the Names and Last Names files), in the
  Virtual Villagers patcher's row order (after the repairs and the records added for older records, the cut names
  before the last names and the numbering after them), each planned again on the files the rows before it left,
  each person given a `Renamed` record with How "Repair Saves & Logs (<row>)", and neither is asked about by the close-time check. The
  Family Tree Maker's **Number duplicate names** asks (OK / Cancel) to number them in the save and logs too, in the
  tree's own order, through the same Repair. Every Repair is also written to the Run Log. Tests:
  `tests/test_number_and_cut_names.py`.
- **Check logs automatically** (a box under them, on by default) is the Virtual Villagers patcher's close-time check.
  When the game is patched, `vf2checklogs.ini` is written beside `vf2history_b200.dll` (Automatic, the Python that
  runs the patcher and the patcher's folder; removed when the Family History log is off). When the game starts, the
  Family History DLL starts `src/vf2_close_check.py` with the game's process id and does nothing else; no executable
  byte changes. After the game closes (quit or crash), every family whose save was written while it ran is checked
  with Check Saves & Logs' own checks, and only if Repair could put something right one window asks Repair or Not
  now (Repair backs up first; Not now changes nothing). If Python or the patcher folder has moved, nothing starts.
  Unlike Virtual Villagers, the check runs after the game has closed, not in a hook in the game's quit, so it never
  holds up the quit and needs no executable change. Not yet tested in a running game. Tests:
  `tests/test_close_check.py`, `tests/test_b200_family_history.py -k test_startup`.
- **Last Names...** keeps a family's last-name rules and gives everyone the family tree knows last names: the
  living at home and every earlier generation, the dead included (the Virtual Villagers patcher's "Rename in game +
  logs" and Random last names; Virtual Families 2 has no Repair window, so it is a window of its own). The family
  rule (From the father, the default; From the mother; 50:50; Random from the names the family has ever used) and
  each living member's own rule for their children (the same, or Random from the list), which always beats the
  family's. Every person is listed with their generation; set one last name or pick another rule, and every
  generation's boxes, living and dead, fill in by the rules; brothers and sisters share a name you give one of them (a
  box typed by hand is never filled over). **By generation** (1-30) lists one
  generation, each person with their own box and Random button, and sets or draws one name for all of it.
  **Random last names...** draws from the pool of 151 names for those with none or for everyone, per person or one
  per family (children follow their parents' new names by the rules; adopted children the family's), with a seed
  and Reroll; an earlier record's last name for a living person is asked about, never overridden. **Suggest by the
  rules** gives every generation, living and dead, the names the rules give. A last name the rules do not give is marked with the one they do (never one
  you gave yourself), and **Fix wrong last names** puts them right; **None for all** empties every box; a row with no
  last name is highlighted; **Sort by** orders the list; a tick says whether the second word of a name such as "Mary
  Ann" is a last name. Changed names show in red bold; nothing is written until **Apply**,
  which refuses while the game runs, backs up first as `<date> Before Names` and renames everyone
  whose name changes through Repair Saves & Logs' machinery (the save's records, the Children, Revive and Skin
  Tones files, every Family History record of them, the Family Tree Maker's files, the Names file and the Last
  Names file), adds a `Renamed` record per person and a `Last names given` record, and puts everything back on any
  failure. A living member at home keeps the 18 bytes a name keeps; anyone else may have a longer name. The rules
  are kept in `Patcher\Save N\Last Names.dat`, which Back Up / Restore Saves and Copy / Move /
  Delete Player Slot carry with the slot. See `docs/LAST_NAMES.md`. Code:
  `src/vf2_last_names.py`; tests: `tests/test_last_names.py`.
- **Game Speed...** shows each family's saved speed (Paused, Normal, or any other value raw) and sets it to
  **Paused** or **Normal** in a closed game's save, writing what the game's own Pause / Unpause write (traced in
  the stock exe: Options 0x42269B / 0x4226EA, Space 0x43BC52 / 0x43BC7B, `CGameTime::SetSpeed` 0x427A50, which
  stores 0 for 999): the speed option gs+0x25B18 (10, or +999 when paused) and the saved CGameTime. Paused acts
  as if the game was paused just before it saved; Normal as if the paused family were unpaused now, so the clock
  carries on from where it stopped and each living family member's ageing stamp is set to now, as the paused
  game's two-second update keeps it (0x499872): the paused time is never aged in. It refuses any other speed, an
  unpause that would have removed a dead body meanwhile, and a Pause the stock and the patched game would work
  out differently (more than 2^24 s since the last speed change; the patched build rounds to a float). It backs
  up first as `<date> Before Speed`, writes only the slot save, reads it back, checks no other
  byte changed and puts it back on failure; no log. The slot's Children and Outfits files that matched the save
  are re-keyed to it (as Copy Player Slot does), so the game keeps every extra child and the outfit pictures;
  one that did not match is left as it is. Slow and Fast are not offered: the game sets
  no speed but 10 and the +999 pause. Setting Normal asks first and says the game will catch up the time from then
  until the family is next played (time away, up to 24 hours of it), as when you quit without pausing. Below, as
  in the Virtual Villagers patcher's Repair Saves & Logs: **Set the speed in a backup...** picks one of the
  folder's backups, a save in it and Paused or Normal, asks Yes/No and changes only that backup's copy
  (`set_backup_speed`: the same bytes as above, written through a temporary file, read back, its file time kept,
  and the backup's sidecars for it re-keyed; anything that fails is put back); a tick box pauses the backed-up
  saves still at Normal (backups made before the patcher paused its backups, `unpaused_backup_saves`), and
  **Choose saves...** picks others, then **Set the saves to Paused** (Yes/No) pauses them (`pause_saves`: only a
  family's save in one of a save folder's backups; any other file, a family's own save included, is listed and
  left as it is). The live saves are never written by these. Code: `src/vf2_game_speed.py`; tests:
  `tests/test_game_speed.py`, `tests/test_backup_game_speed.py`.
- **Add Earlier Deaths to Revive...** (new, 2026-11-26; called Revive Records in B210) records each family member of the current generation who died, for the
  in-game Revive purchase (the **Revive** setting, below; `docs/revive.md`). It is the backfill for people who died before
  the patch: read-only sources in the owner's order (their own dead record still in the save, the game's previous
  save and the patcher's Backups, the Family Tree entry, the Family History log and the Names file), every field
  marked exact, inferred or unknown, into `Patcher\Save <N>\Revive[ <n>].dat` (N and N + 20,
  keyed to the save's hash like the Children file, so Copy / Move / Rename / Game Speed / Back Up re-key it).
  Idempotent; backups are done while the game runs, the running game's live saves wait; temp-and-replace with a
  read-back, a replaced file copied to `Revive\Before backfill\<time>` first, a damaged one set aside as
  `.unreadable-K.dat`, and the whole run rolled back if a write fails. Only the dead: never divorced, away
  (college, Boarding School, the Talent Scout) or evicted family members. Age rule: died younger than 20 -> the
  age at death; 20 or older, or not known -> 20 (400 age units) with the career, level and salary at death. Code: `src/vf2_revive.py`; tests: `tests/test_revive.py`.
- **Game Mechanics...** (the Game section) opens a read-only window of how Virtual Families 2 works underneath,
  laid out as the Virtual Villagers patcher's: a link to each group at the top (time and ageing, needs and upkeep,
  health and sickness, old age, pregnancy and babies, careers, money and interest, leaving home, dating, marriage
  and the next generation, Random Events (Email and Popup Events), weather, messes and malfunctions, collectibles, the Flea Market and On
  Sale, and a chance-and-timer index), every time a real time at normal speed and every chance the game's exact
  one. Each line shows its label: **VERIFIED-E** (the B200 core exe's own routine run as linked in unicorn and
  every outcome counted), **VERIFIED-C** (read from the exe's own code on a traced call path) or **UNCONFIRMED**.
  Patcher options (0 in the core exe) are shown as options, both ways. The facts come from
  `docs/game-mechanics/spec.md`; the rules settled for the window are pinned against the exe by
  `tests/test_game_mechanics_b200_exe.py` (set `VF2_B200_CORE_EXE`): time away (up to 31,000 s in full, 31,000 s
  up to 24 h away, 24 h when longer), a paused clock that stops, the Grains-slot extra food group for family
  members without a career, interest of at most 2 missed days, Brokerage bought again giving 1%, malfunctions that
  roll while paused, and a Flea Market that never rotates in B200. Its **Family members** group lists every person
  of the family chosen at the top of the window, as the save holds them: age, health, symptoms and infections, the
  Details screen's bars and the hidden needs, food groups, career, level, progress and salary, likes and dislikes,
  "Wants kids?" and fertility, spouse, parents, children, a pregnancy and the whole name from the patcher's Names
  file (`src/vf2_game_mechanics_family.py`, tests `tests/test_game_mechanics_family.py`). As in the Virtual
  Villagers patcher, a running symptom's or food group's end shows a **live countdown** after its date ("(in 12 min
  03 s)", one timer, no file read; only real-time timers the save keeps count down, not ageing, a pregnancy or a
  career). The line under the family says when the save was last written and, in red, when the game is running.
  **Refresh** reads the families and the save again; **Auto-refresh every 30 seconds** is off by default;
  **Browse...** picks the game's exe for the save folder, kept in the patcher's settings file
  (`docs/game-mechanics/spec.md` section 26, tests `tests/test_game_mechanics_live.py`). It never writes a save.
  `python scripts/export_game_mechanics_claims.py <folder>` writes every line with its label and evidence.
  Code: `src/vf2_game_mechanics.py` (the lines) and `src/vf2_game_mechanics_window.py`; the window:
  `docs/game-mechanics-window.md`; tests: `tests/test_game_mechanics.py`.
- **Family Tree Maker...** (the Family Tree Maker section) draws a family's tree from its save, the Virtual
  Villagers / Virtual Families 1 Family Tree Maker ported to Virtual Families 2 (VV main cdcface3): one row per
  generation of the save's own Family Tree (parents, the heir and the one who married in, up to six children, and
  children 7 to 28 from the Up to 28 Children file of that very save), each face the game's own head sprite
  (`Images\male_heads00.png` / `female_heads00.png`, column 5, the row the head value), with marks, shapes,
  colours, stickers (the Virtual Families, Virtual Families 2, Fish Tycoon and Plant Tycoon logos), backgrounds (the owner's 27 pictures), pages and PNG/JPG
  export. Under each portrait, where they apply (each a tick box, on by default): Founder, Runner, twins, Married
  in, Heir, Husband N / Wife N (by each spouse's own sex; numbered only when the Family History log saw the first
  marriage), Remarried, Divorced, Adopted, the Random Event ("Popup Event: The Little Visitor"), the career as the
  game words it ("Novice Engineer"), Left home and "Deceased: <cause>". The save is only read. What no record says
  is shown as unknown, never guessed. The tree file
  (`Patcher\Save <N>\Family Tree.tree`) keeps the
  player's edits and every member the tree has ever seen in that save, so a spouse who died with no children, an
  earlier spouse after a remarriage, a divorced spouse and a founder who died childless stay on the tree once seen.
  When the Family History log is there (`...\Save <N>\Logs\Family History`), it adds twins and triplets, causes
  and ages at death, earlier marriages, why someone left home and which event brought an adopted child. The
  **Family Member Info** tab has a **Relationships** dropdown (the Virtual Villagers patcher's, v1.35.85): pick a
  kind of relative, such as "First cousins (6)", to list everyone of that kind by name, and click a name to select
  them on the tree. It covers parents, children, full and half siblings, twins and triplets, grandparents and
  grandchildren of any generation ("Great-great-grandmother", then "3× great-grandmother"), aunts, uncles, nieces,
  nephews, great-aunts, cousins of any degree and removal, half and double forms, partners (the other parent of a
  child), in-laws and step-relations, worked out only from the parents the tree records. The living, the dead and
  those no longer in the house are all listed, the dead and the gone marked. Read-only. Two family members with the
  same name and look are two people, each with their own age, parents (their own seat in the save's Family Tree,
  never chosen by name), number and edits; an edit an earlier build made for both is kept in the tree file but
  shown on neither. A title line you retyped keeps your words, with its counts and date those of the tree now.
  Big trees are laid out several times faster, the picture exactly the same. Code:
  `src/vf2_genealogy.py` (the family), `src/vf2_family_history.py` (the log), `src/vf2_tree_memory.py` (the tree
  file), `src/vf2_family_tree.py` (the picture), `src/vf2_family_tree_window.py`, `src/vf2_member_info.py`,
  `src/vf2_relationships.py`, `src/vf2_tree_editor_tools.py`, `src/vf2_line_colours.py`, `src/vf2_gdiplus.py` and the pictures in
  `src/family_tree_backgrounds/`; the evidence: `docs/family-tree-maker.md`; tests: `tests/test_family_tree.py`
  and `tests/test_family_tree_memory.py`, `tests/test_relationships.py`, `tests/test_tree_namesakes.py`,
  `tests/test_tree_big_speed.py`.
- **Game Text...** (called Game Font Text in B207) opens Picture Studio on its **Text** tab (between Make your own
  and Everything, as the Virtual Villagers patcher's), which writes any text in the game's own four fonts and saves
  it as a PNG at Picture Studio's size and margin: a text box (a sample with accents, and **Clear**), the font,
  **Align** (the Virtual Villagers patcher's four: left, the game's centered, each line centered, right), the
  game's tint colors with **Opacity**, a wrap width, a live preview drawn exactly as the game draws text
  (`src/vf2_game_text.py`, proved against the game's own code) on VV's backgrounds or a checkerboard, with
  **Outline the letters that are not the game's own (preview only)** and its legend, and a character picker
  (accents by language, and any Unicode character by name or code). Letters the fonts lack are patcher-made in
  the fonts' own style and labeled "(patcher-made)". Code: `src/vf2_text_tool.py`,
  `src/vf2_game_text.py`, `src/vf2_glyph_maker.py`, `src/vf2_glyph_render.py`, `src/vf2_game_fonts.json`.
  "As Use Unicode Font draws it, with:" previews the text in a chosen Windows font as that setting draws it.
  Under the text box, VV's name-fit line: "As a family member's name: N bytes as the game stores it", and
  whether that fits the limit the ticked rows give: Render Unicode with In-Game Fonts or Use Unicode Font
  (`vf2_game_text.NAME_BOX_BYTES`, 1,200), else the stock game's box (`vf2_names.MEMBER_ROOM`, 18). It follows the
  rows while Picture Studio is open; opened without the patcher window it gives both, red past 18.
- **Unicode Font...** picks the font **Use Unicode Font (overrides in-game fonts)** draws the game's text with
  (as VF1 v1.7's): the modded game folder, any installed font (with a search) or a .ttf/.otf/.ttc file, a
  preview of the game's four fonts drawn as the game will draw them, and Save. Code: `src/vf2_unicode_font.py`;
  tests: `tests/test_unicode_font.py`.
- **Picture Studio...** (called Picture Maker until 2026-12) draws family members exactly as Virtual Families 2 draws them and saves them as PNG
  pictures with a clear background: the Fish and Plant Tycoon patcher's Picture Studio made for this game. **From
  my save** lists everyone in a family's save by where they are (at home, left home, died, earlier generations only
  in the Family Tree) and the Male and Female Outfits in the tool tray; someone whose sex was changed (Change sex) is
  one person there, as on the Family Tree (`src/vf2_sex_changes.py`). Every family member, at home or not, can be
  drawn every way the game draws people (the owner, 2026-12-07: "we should always be able to choose all the
  posings"): in the house (any of the 56 body frames: walking NE/SE/SW/NW, 15 actions, 9 sitting and lying; any
  of the 12 head turns; the shadow; an expecting mother's 1-3 babies in her arms; the main menu's family too), on
  the Details screen (the big body and big head, 3 head turns; Adoption and the marriage proposal too), on an event
  screen (head turned or facing you), as the main screen's portrait (`theMainScene::DrawUI`: the event draw at 1.2,
  facing you, scaled up by the blitter's nearest-pixel path), in the Family Tree as a parent (`DrawParent`, full
  size) or as a child (`DrawChild`, 60%), and their outfit as the tool tray shows it. A way the game never draws
  them in this save (someone who left home or died is drawn only in the Family Tree) is marked "not drawn so for
  them in this save" and the preview says what it is drawn from; a way that cannot be drawn (a person's way for a
  tray outfit) is marked "not available" with the reason, never drawn some other way; every grayed-out choice is
  named under the choices with its reason. Every age has art for every way (the game draws every age from the same
  cells). `CVillager::DrawDetailVillagerParents` (the parents' small pictures) is not offered: nothing in the game
  calls it. A tray outfit is drawn as the tray draws it (column 14 of the actions sheet at
  70%), with its own picture when the patcher's Outfit Pictures file is there for that very save, else the last
  one of its sex bought, as the original game shows them. **Make your own** offers both sexes, every age (the body
  drawn at age / 700 + 0.5 and the head at (age / 14 + 80) / 100 below 14 years, the old head from 45 years), all
  50 heads (the patcher's 100 hairstyles), all 50 outfits (Discount 0-31, Department 32-43, Designer 44-49) and,
  with a patched game, the patcher's four Holiday outfits (50-53), drawn from the patcher's own frames where the
  game's cell would go. In both tabs a family member in the house can **carry** any item: all 187 carried-item
  pictures the game has (the 91 cells of `carrying.png`: household things, food, tools, toys, the baby; and the 96
  of `collectables_small.png`: the 60 collectibles, socks, wrappers, weeds, dirt smudges, cobwebs and the Holiday
  ornaments), each named and marked: 151 are carried in the game (the actions that carry them are listed); 5 are
  **unused in the game** (the empty basket, the soda bottle -- carried only by the patcher's patio drinks -- the
  paint can, the TV remote and an extra leaf picture: no action in the game's code carries them); 31 are **never
  shown** (the baby as a carried value, which the carry draw skips; the cobwebs, which nothing makes; the Holiday
  ornaments in the original game; and 16 empty cells). They are drawn as `CVillagerManager::DrawCarriedItems`
  draws them: a `carrying.png` cell 10 left and 10 up of the carry place, a collectible at the place itself, never
  scaled, 10 lower in body positions 2, 9, 17 and 18 and 20 lower in 23 (the body position follows the frame, or
  can be picked), behind the family member when the frame faces NE, NW or N. The 12 empty `carrying.png` cells can
  never be drawn by any carried value (79 or more draws the collectibles sheet), so their position is not from the
  game. A save does not keep what anyone carries; the game draws carried items only in the house. Which values the
  game carries is read from every `PlanToCarry` call in the objects (`src/vf2_carried_items.json`, made by
  `scripts/build_vf2_carried_items.py` with `tests/vf2_carry_scan.py`). **Patched look** follows the game folder
  chosen (on when it has the patcher's frames). The window is shaped as the Virtual Villagers patcher's Picture
  Studio: 1220 x 820 (at least 780 x 520), one top row with the save folder, the family, then **Game folder:** with
  **Find game...**, a **PNG pictures** box (**Size:**, **Small clear margin**), a help window with a scroll bar
  (Esc closes it), and it does not hold the patcher while open. PNGs
  are cut to the drawn pixels (with a small margin, or none) at the game's size, 2x or 4x (crisp) or a custom size
  (smooth). **Save PNG...**, **Save all in this group...** and **Save the whole family...** sit in one row under the
  choices, as the Virtual Villagers patcher's three: the group's pictures go into a new folder "<family> -
  <group>", each "<name>.png" ("(2)" when taken); the whole family goes into a new folder "<family> - Virtual
  Families 2", a folder for each group (a group folder that cannot be made is named under "Not saved" and the
  rest are saved). The pictures come from your own game folder; no game art ships. **Find game...** checks the
  folder picked (refused, with the reason, when its Images does not have every picture the game draws family
  members with) and copies the pictures once into **Picture Studio Pictures** beside the patcher, with a
  manifest of each file's size and SHA-256 that is checked before the copy is used; Picture Studio and its
  Everything tab read the copy from then on (as the Virtual Villagers patcher does), and the game folder itself
  only if the copy cannot be made. Saves and game folders are only read (My pictures' "Put my pictures in this
  game folder" is the one thing that writes, and the copy is made again after it).
  How it is checked (`tests/test_picture_maker.py`, with the B200 desktop objects and the original game): the game's
  own `CAnimManager::LoadAssets` builds the link points (`src/vf2_people_links.json`, made by
  `scripts/build_vf2_people_links.py`), and `DrawDetailVillager`, `DrawEventVillager`, `DrawVillager` with
  `DrawCarriedItems`, `CFamilyTreeScene::DrawPeep` and `CInventoryManager::DrawItem` run under unicorn
  (`tests/vf2_people_emu.py`): every draw planned is the game's (image, cell, place, size); the game's blitter
  `BlitRectWithAlpha` runs on real cells and every scaled pixel matches; whole pictures match a Pillow composite of
  the game's sheets pixel for pixel. Every carried value (0-174) is drawn by `DrawVillager` with `DrawCarriedItems`
  in 10 frames, body positions, ages and sexes and must be Picture Studio's draw, and whole pictures with carried
  items match a Pillow composite pixel for pixel. Not checked against the game: the expansion outfits' placement (taken from the
  patcher's own generated drawing code, not run), an expansion outfit's tray picture, the patcher's ornament spawning
  (the ornaments' carried draw is the game's own), and anything in a running
  game (it was never started). The Family Tree's own frame is not drawn, and the house view is the normal zoom with
  the family member standing on the floor. Code: `src/vf2_picture_maker.py` (the window and the save),
  `src/vf2_people_pictures.py` (the people as the game draws them), `src/vf2_picture_image.py` (the pictures, the
  PNG reader and writer, the game's scaled draw).

  **Everything** (the fourth tab, after Text; named as the Virtual Villagers patcher's; the same pictures as the Virtual Families 1
  patcher's Every picture tab) lists every picture the game
  has (about 16,700 with the original game), in VF1's 16 categories (meters and bars, buttons and controls, dialogs
  and panels, icons and cursors, fonts, house and yard, furniture and objects, food and cooking, weather, day and
  night, effects and animations, animals and insects, people, store, collectibles and collections, screens and
  backgrounds, the patcher's own pictures). **Find** searches; **Show** narrows the list to the pictures the game
  shows, the unused ones, the ones not checked against the game, or the patcher's own; the **Pictures** column counts
  them, and a horizontal scroll bar shows the long names. **Save PNG** saves one; as in the Virtual Villagers
  patcher, **Save all of this** saves every picture of the picked one's own group (a button's states, a bar's
  levels; VF2 has one picture a line where VV has one thing a line) and **Save all** the category chosen beside it
  ("Every category": all) into a new folder "Virtual Families 2 - <category>"; **Save all in this group** / **Save
  all shown** save the picked group or what is shown. Each goes into a folder per category (game size, 2x, 4x or
  custom; cut to the drawn pixels, or kept at the picture's whole size), and saving can be stopped.
  - **Every picture file**, whole, and every cell the game cuts from it: all 632 entries of `theGraphicsManager`'s
    image table, cut as `ldwImageGrid` and `GetCellRect` cut them (11,922 cells), every other Images file (the map
    tiles, fonts and splash screen the code loads by name), icon.bmp; the four table files the game lacks are
    listed with nothing to draw.
  - **Assembled pictures**, as the game draws them: the Details screen's five bars and the loading bar empty, full
    and at the levels where their look changes, on their own trough (the screen behind them); the achievement
    progress bar; every button strip in its three states, check boxes, choices, the volume slider; 13 dialog
    backdrops tiled at the sizes the game opens them, message boxes with the life-event pictures, tips and their
    arrows, the play screen's tool tray, the family tree's frames; mouse pointers and the selected-villager ring;
    the four fonts with every glyph and sample text in each color the game uses; the yard and house from the 16
    map tiles, every renovation, yard hole, leak, door, curtain and home improvement; weather (haze, lightning, a
    sunbeam, fog) and night at each darkness level with the lamps of `lsmap.dat`; every pet in every animation
    frame and direction, birds, insects, butterflies, bubbles and every effect frame; every furniture item in every
    orientation and, where it animates, with its animation joined; the store's boxes, item pictures and menu
    buttons; every collection page; the game's screens with their fixed overlays.
  - **(unused)**: a picture, cell or assembled picture no reached code draws carries the label and the reason, proved
    from the code (737 with the original game), for example LoadColor and the two meters no code calls, the
    hummingbird, dragonflies and reef fish, the wind leaves and hail, three light masks no lamp uses, the font
    Segoe24 (loaded but never drawn), the effects no code starts, and the five files nothing names.
  - **(patcher)**: in a patched game every Images file that is not the original game's (new or changed), and the
    patcher's own family tree backgrounds.
  - Anything not proved by emulation says **Not checked against the game**, with the reason.
  Which pictures the game uses is computed from the objects by `scripts/build_vf2_image_table.py` (a call graph
  from `WinMain` and the C runtime's start-up tables, every computed image id resolved) into
  `src/vf2_game_pictures.json`. JPEGs are decoded by `src/vf2_jpeg.py`, byte for byte as the game's own
  libjpeg-9.dll decodes them for SDL2_image (41 of 41 JPEGs checked; Pillow differs by up to 67 levels on the 4:2:0
  map tiles); `src/vf2_small_formats.py` reads icon.bmp and the GIF. The pictures are copied from the game folder
  into Picture Studio Pictures (`Everything\Virtual Families 2`) the first time the tab is shown, and read from
  there; no game art is in the repository. Code: `src/vf2_game_pictures.py` (catalogue, drawing),
  `src/vf2_art_sheets.py` (files and cells), `src/vf2_art_meters.py`, `vf2_art_ui.py`, `vf2_art_house.py`,
  `vf2_art_misc.py`, `vf2_art_screens.py`, `vf2_art_fonts.py`. Checked: `tests/test_game_pictures.py` (the data
  file is the objects'; `GetImage` and `GetCellRect` run in Unicorn for all 628 entries the game has and cut every
  cell where the catalogue does; the tab), `tests/test_picture_usage.py` (the usage recomputed from the objects),
  `tests/test_art_*.py` (each runs the game's own drawing functions in Unicorn and requires every draw of every
  assembled picture to equal the game's: file, cell, place, scale, fade, fills, clipping; the night fill and masks
  pixel for pixel), `tests/test_jpeg_decoder.py` (libjpeg-9.dll itself in Unicorn on every JPEG). Not checked:
  pictures the game draws faded or scaled are placed exactly, but a fade can differ by 1-2 levels from the game's
  blend and a picture drawn above its own size (birds, bubbles) is shown at 100%; interface text is not drawn.

  **My pictures** (the fifth tab; the Virtual Villagers patcher's Picture Studio way of making a picture, for this
  game's own picture slots, the same tab as the Virtual Families 1 patcher's) puts your own picture in place of one
  of the game's: any picture file of the game folder's Images and its subfolders (Images\DRM excepted; in a modded
  copy the patcher's own too, such as the LDW posters, the new couches and the custom map images), with its size
  and, where the image table cuts it into cells, each cell. Make yours from a PNG or JPEG file, from text in the
  game's four fonts (drawn by `src/vf2_text_tool.py`'s `render_text`, exactly as the Text tab draws it, in any
  color) or from the picture shown on another tab (the Text tab's too); fit it (inside with clear edges, stretched, filled and cut, or
  at its own size) into the whole picture or one cell, on a clear picture or over the game's (a .jpg is always
  over it, and gets a real baseline JPEG from the patcher's own writer). The game's picture and yours are shown
  side by side. **Keep as my picture** saves it at the slot's exact size and format in the patcher's own
  `My Pictures` folder (one kept before goes into `Earlier`, a removed one into `Removed`: nothing is deleted).
  **Put my pictures in this game folder** asks first (Yes/No; No does nothing), then writes them into a modded
  copy only, keeping each replaced file in
  `Virtual Families 2 Patcher Files\My Pictures\Originals` with a record of both SHA-256s; **Put the game's
  pictures back** moves each original back where the slot still holds your picture. Patching keeps them: before
  the offline patcher checks the folder it puts the originals back (so every SHA-256 it checks is its own file),
  and when it has finished it puts your pictures in again (a slot whose size changed is skipped and said so in
  the patch log); a failed patch puts them back the same way; a dry run changes nothing. No exe change. Code:
  `src/vf2_my_pictures.py`, `src/vf2_my_pictures_tab.py`; checked by `tests/test_my_pictures.py` (the JPEG writer
  against the game's libjpeg-9 decoding, cells, keep / install / put back to the byte, a real output-folder
  reconfigure whose asset patch writes the same file, the tab, and text drawn exactly as the game's fonts).
- **How to Use...** opens the guide: every topic in a list, one short page per control. A small **?** button beside each control
  opens the page for it. The pages are `src/vf2_how_to_use.json`, read by `src/vf2_how_to_use.py`.

The code is `src/vf2_save_backup.py`, `src/vf2_rename_family.py` and `src/vf2_game_speed.py` (no Tk; the
latter two read saves through `src/vf2_save_reader.py`), `src/vf2_tools_gui.py` (the Tools tab) and the two guide files;
`work/` holds the copies the exporter ships (`GUI_TOOL_FILES` in `work/export_offline_patch_bundle.py`), and a
test keeps the two trees identical. Tests: `tests/test_save_backup.py`, `tests/test_rename_family.py`,
`tests/test_tools_tab.py` and `tests/test_how_to_use.py`.

After extracting a release, run `Launch_GUI.bat`. The exported bundle also contains `How to Use.txt` with player-facing instructions.
Release bundles include the instruction-only `vf2_crash_capture.py` helper and
an unfilled exact-build manifest template for optional crash QA. Neither the
patcher nor that helper changes the registry or launches VF2; any generated WER
instructions must be reviewed and run manually by the player.

The game's own save-writing path is left alone. `theGameState::SaveCurrentGame` and the per-class `SaveState` serializers are not modified, and the build asserts their stock byte spans and record counts.

The load path is mostly extended by wrappers that run the native `LoadState` first and then reconcile achievements or re-apply the autonomous behavior table in memory. There is one exception: with custom achievements included, five byte spans inside `CAchievement::LoadState` are rewritten so that the reserved-tail validation and clearing ranges cover the custom achievement IDs instead of the stock ones. That changes which ID range the loader validates and clears, not the layout of the record it reads.

## What's included

*Accuracy audit: 2026-09-24, against the shipped B196 bundle. Claims below were
checked against `manifest.json`, the release notes and the owner's confirmed
play reports; superseded claims are marked rather than deleted.*

The GUI reads its checkboxes from the shipped manifest, so the exact list follows
the release you downloaded. The B222 bundle offers 88 settings: B221's 86 plus **Fraternal Twins/Triplets**, off by default, and **Louder Pet Sounds**, on by
default, both from B222's in-place updates. The B221, B220 and B219 bundles offer the same 86 settings as B218's, and no default changed. The B218 bundle offers 86 settings: B217's 85 plus **Custom
Stuff: Your Own Likes and Dislikes**, on by default. The B217 bundle offers 85: B216's 84 plus **Custom Stuff: Your
Own Names**, on by default. The B216, B215 and B214 bundles offer the same 84 settings as B213's, and no default changed. The B213
bundle offers 84 settings: B212's 81 plus **Number Duplicate Names
Automatically**, **Family Event Packs** and **Random Events Scale With Money**, from B213's in-place update (B213's
first upload offered 81). The B212 (PREVIEW) bundle offered 81 settings: B211's 71 plus **0.1-10x Collectible
Frequency** (split from Event Frequency), **Full Names on the Details Screen**, **Scrollable Item Slots (like the
Decorate tab)**, **Add the Red Ball**, **Change Sex and Gender Presentation**, **Original Looks** and **All
Children Collect Together**, and from its in-place update **Details Screen Upgrades**, **Furniture Layering** and
**Free Placement** (B212's first build offered 78).

That number is not simply the count of settings the patcher defines, which is
89 now (88 before **Louder Pet Sounds**; 87 before **Fraternal Twins/Triplets**; 86 before **Custom Stuff: Your Own Likes and Dislikes**; 85 before **Custom Stuff: Your Own Names**; 84 before **Random Events Scale With Money**; 83 before **Family Event Packs**, the row of its own the owner gave More Events' family-friendly packs; 82 before **Number Duplicate Names Automatically**, as for B213's first upload; 79 for B212's first build, before **Details Screen Upgrades**, **Furniture Layering** and **Free Placement**; 72 for B211). The settings list drops any optional setting that has no packaged source
assets -- in B201, as in B180, the two named just below -- and the export adds
one setting of its own, `core_assets`, which copies the support files and
generated assets that are not tied to a single feature. So 89 defined, less 2
without packaged assets, plus 1 generated, is the 88 the GUI shows now (87 before Louder Pet Sounds; 86 before Fraternal Twins/Triplets; 85 before Custom Stuff: Your Own Likes and Dislikes; 84 before Custom Stuff: Your Own Names; 83 before Random Events Scale With Money; 82 before Family Event Packs; 81 before Number Duplicate Names Automatically, as B213's first upload and B212's in-place update offered; B212's first build: 79 - 2 + 1 = 78; B211: 72 - 2 + 1 = 71). (B211 offered 71: B210's 49 plus the ten
**Difficulty Sliders**, **Learning Skills Never Fails**, **Last Names**, **Keep the Game's Own Log (ldwLog.txt)**,
**Pick an Event**, **Family Statistics**, **Custom Events**, **Content Filters**, **Content Notes**, **More Events**,
**Every Random Event Can Happen**, **Sharp Full Screen Picture (AI 4K Filter)** and **Skin Tones**, which B210 held
(below).) (B210 offered 49: 51 - 2 - 1 + 1, less 1
held, B209's 48 plus **Revive**: the owner held **Skin Tones** out of B210 (2026-11-28) while the skin mask pictures
were looked at, so B210 has no Skin Tones setting, DLL or masks and its Tools tab has no Skin Tones... window. The owner
offers it again in the next release, a "(PREVIEW)" release, 2026-11-30, with the masks as they are.) (B208 offered 48: 49 - 2 + 1, B207's 47 plus **Translations**; B207 offered 47: 48 - 2 + 1, B206's 43 plus **Render Unicode with In-Game
Fonts**, **Use Unicode Font (overrides in-game fonts)**, **Copy and Paste in Text Boxes** and **Title Screen
Player Name Box**. The B206 bundle offers 43 settings:
44 - 2 + 1, B205's 41 plus **Free and Guaranteed Cheats** and **All outfits and hairstyles always for
sale**, both off by default. B205 and the final B204 rebuild, which added **All 36 Flea Market goods** and
**R Refreshes the Store**: 42 - 2 + 1 = 41; B205's two website fixes are part of Fix Vanilla Game Bugs, not
new settings. The first B204 bundles:
40 - 2 + 1 = 39. Before
the Family History log it was 39 - 2 + 1: B202's and B203's bundles offered 38 settings;
before Up to 28 Children existed the same sum was 38 - 2 + 1: B201's bundle offered
37 settings; before Time Controls the B198 through B200 bundles offered 36,
and before Fix Vanilla Game Bugs the B197 bundle offered 35.)

**A missing checkbox does not mean a missing feature.** That filter asks only
whether a setting has files to copy, so a feature built as *code* rather than
as assets has nothing to package and drops off the list while still being
installed with the executable patch. **Allow Same-Sex Marriage is exactly that
case, and it works in B196.** Only one of the two below is genuinely not
applied.

Two of the entries below do not appear as their own checkbox in the GUI. They
are **not** the same case, and an earlier revision of this README wrongly
described both as simply absent:

- **Allow Same-Sex Marriage** **works, and always has.** It is not a packaged
  asset but compiled code, built into every patched executable and installed
  with the rest of the executable patch. Its choice is a byte saved with
  your game (inside the inventory record), not a section of the executable,
  so it survives a relaunch. You choose it in game with the **Marriage
  Candidates** Special Upgrade (Opposite sex, Same sex or Either; it replaced
  the Enable Same-Sex Marriage toggle), which exists only when **Cheat Upgrades** is
  ticked (see
  [Cheat Upgrades in detail](#cheat-upgrades-in-detail)), which is why it needs
  no checkbox of its own. **Corrected 2026-09-24:** this README previously
  listed it as "not offered by the bundle", which told players a working
  feature does not ship. It does ship. The bundle's settings list simply drops
  entries that have no packaged source assets, and a code-only feature has
  none -- that is a quirk of how the list is built, not a missing feature.
  **Corrected 2026-09-29:** this entry previously said the feature is "carried
  in the `.vf2same` section". No B196 executable has a `.vf2same` section; the
  toggle moved into the saved inventory byte because a section byte reset on
  every relaunch.
- **Transparent Store Bar** genuinely is not applied. Unlike the above it is a
  pure image swap, and its replacement image (`main_no-comm.png`) lives in the
  `OptionalVisualMods` tree rather than in this repository, so the export has
  no art to package and nothing to apply. Absent since at least B174.1.

Do not confuse **Transparent Store Bar** with **Store Scroll Bar**,
**Transparent Menu Bar** or **Transparent Decor Tab**. Those are three separate
settings, and all three *are* present and enabled by default in B196 --
verified against the shipped `manifest.json`.

### Main patches (on by default)

- **Patch game executable** - verifies a vanilla `Virtual Families 2.exe` and writes a clearly labeled modded EXE into a separate modded folder.
- **Add mobile Holiday furniture** (on) - mobile Holiday furniture records and generated assets. **All 28 pieces work in play, the Christmas trees included** (confirmed by the owner, 2026-09-24), and all 28 ship their own placement maps. **Corrected 2026-09-24:** this entry previously read "decorative for now". That was wrong twice over. It implied the whole set was inert, and it rested on a generator comment saying the two Christmas trees get deliberately emptied maps -- but the shipped maps are not empty. **Corrected again 2026-09-29, with the maps decoded per setting:** this setting on its own installs placement maps with **0** occupied cells for all 28 pieces (so, on its own, the set really is decorative). The occupied maps come from **Add mobile furniture behaviors**, which replaces 23 of them -- `ChristmasTree1.png.fmap` with 14 occupied cells and `ChristmasTree2.png.fmap` with 13. The Candy Cane, Christmas Cookie, Poinsettia and both Wreaths keep empty maps in every configuration. The earlier figures here ("11 occupied cells each, more than the 7 in a working Wreath") matched no shipped configuration. The owner's in-play confirmation stands: it was made with both settings on, which is the default.
- **Add Holiday outfits** - Holiday outfit body values and runtime frames; needed for Holiday rows in the expanded Outfit store.
- **Add expanded Outfit store** - Outfit store rows for body values 0-49, icons, independent tray items, and body-field sync.
- **Add additional mobile-exclusive furniture** - the non-Holiday mobile furniture set.
- **Add unused pets** - restores the unused Turtle and Hamster pets.
- **Add VF3 TV assets and recognition** - VF3 TV furniture, private animation strips, and TV fmap recognition.
- **Behavior Patches** - the behavior-only executable overlay. See [Behavior Patches in detail](#behavior-patches-in-detail).
- **Text fixes** - miscellaneous string corrections.
- **Fix Vanilla Game Bugs** (`.vf2bugs`, on) - fixes bugs in the original game's menus, its tool-tray outfits, a startup crash, an overlong server error text, a rare rain crash, a file closed twice, a new family that was not saved, the frozen picture after alt-tab, the mouse in full screen and the e-mail hint's "{him/her}". You can untick it to get the stock behaviour back; it is one byte in the patched executable (plus, for the outfits, the companion DLL that byte loads, which starts the two SDL fixes' DLLs and the e-mail hint's), not a separate build.
  - **Start Over** on the title screen asks "Are you sure you want to restart the current game?" before starting a new village, instead of continuing the current one.
  - **Settings > Pause Game: Yes** while the game is already paused no longer leaves it stuck paused after one Space press. The stock game added the pause offset a second time.
  - The invisible **Change Player** click spot a little above and left of the title buttons (the Manage Games button's old position) is removed. Manage Games itself still opens Change Player.
  - The title screen refreshes every time you arrive on it, and again when Manage Games or the new-player name prompt closes. It shows the current player's name, keeps the **Manage Games** button (the stock game dropped it for the rest of the session after the last player was deleted), and labels the first button **Play** or **Continue** according to whether a village exists.
  - **Startup crash** (after B204; executables built after it carry the fix): at every start the game asks LDW's server to log in (`ldwsoftware.com/game_backend/login.php`, later `message.php` and `poll.php`), and its one reply reader reads up to 2,048 bytes into a 2,048-byte buffer and then writes an end marker one past the last byte read. LDW's server now answers with the PHP script's own source (about 3 KB), so the marker landed past the buffer and the game closed itself (error 0xC0000409) about 20 seconds after it started, whenever the reply arrived. Now the reader takes at most 2,047 bytes, so the marker always fits, and a reply that filled the buffer (cut short) or begins with `<` (a script or a web page; the server's real answers are JSON or plain text) is handed on as no reply, the path every reply handler (log in, messages, polls, votes, promo codes) already takes when the server does not answer. A short real answer is handed on unchanged. The callback was run under emulation, with a 3,125-byte PHP reply and with short real-looking answers (`tests/test_server_reply_guard.py`); **not yet tested in a running game.**
  - **Server error text** (B205): when a server answer carries an error, each of the six reply handlers (log in, messages, polls, votes, promo codes, purchases) writes a "Server error" note with that error text into a 256-byte stack buffer with an unbounded `sprintf`, so an error text longer than about 220 characters ran over the stack cookie and the game closed itself (0xC0000409). Now that one call goes through a bounded format (256 bytes, always terminated), so the note is cut to fit; a note that fits is byte for byte the original. LDW's server sends no such answer today. Every handler was run under emulation with a 1,000-character error and with short ones (`tests/test_server_error_text.py`); **not yet tested in a running game.**
  - **Rain crash** (after B205; found by the divide-by-zero audit that followed Virtual Families 1's bank crash): the rain draws each raindrop as a short line from its head to where the head was a moment before, and the line drawing divides by the line's length. When rain starts, every drop gets a new head but keeps its old tail until the next update, and that same frame is drawn first; a drop whose new head lands exactly on its old tail is a zero-length line, a division by zero, and the game closed (rare: about one rain start in many thousands, most likely the first rain after the game starts, when every tail is at the top-left corner). Now a zero-length line draws its one pixel, as any line's first pixel is drawn; every other line is drawn exactly as before. The audit checked all 185 integer divisions in the game's code; this is the only one the running game can reach with a zero (the bank chart, which crashes Virtual Families 1 at $0, divides in floating point in Virtual Families 2 and cannot crash). The stock and fixed line drawing were run under emulation (`tests/test_divide_by_zero_audit.py`); **not yet tested in a running game.**
  - **Pet animation file closed twice** (after B205): at every start the game reads the pets' link points from `Assets\petanimpts.dat` and then closes the file twice (two `fclose` calls on the same file), which the C runtime treats as an error on a stream it has already freed. Now it is closed exactly once; the points read are byte for byte the same. Run under emulation with the shipped file (`tests/test_pet_points_single_close.py`); **not yet tested in a running game.**
  - **A new family saved right after the Adopt button** (after B210; Virtual Families 1's patcher fixes the same bug): the original game saves when the intro story starts, before anyone is adopted, and then only every 10 minutes (its autosave) or when you quit through the menu. A family closed any other way (the window's X, Alt+F4, a crash) within 10 minutes of its adoption came back as that earlier save, with nobody in it; Next Generation, the same button, came back as the old generation. Now the game saves itself, with its own save, right after the Adopt button has done everything it does. Run under emulation on the game's own handler (`tests/test_adoption_save.py`): stock it never saves, fixed it saves once, last, and with the byte 0 it is the stock handler; never tested in a running game. Needs the executables rebuilt.
  - **Outfit pictures** (B204 in-place update; executables built after it carry the loader): every **Male Outfit** and **Female Outfit** in the tool tray keeps the picture it was bought with. In the original game buying an outfit copies its picture into one field per sex and the tray keeps only the item and its uses, so every outfit of a sex in the tray showed, and put on, the last one bought. A companion DLL (`vf2outfits_b200.dll`, in the Virtual Families 2 Patcher Files folder; its loader rides this setting's `.vf2bugs` byte) keeps each tray place's own picture: set when it is bought, moved with it when you rearrange the tray, used for its picture in the tray and in your hand, and given when you drop it on a family member. Each save's pictures are kept beside it in `Patcher\Save <N>\Outfits[ <n>].dat` in the save folder (versioned and checksummed, written after the game saves, used only when it describes the save just loaded; the game's own backup of the previous save keeps its own). The save file itself is not changed. Outfits bought before the fix, or in a save without the file, show and give what they did before; a damaged file is moved aside and a file another program holds is never replaced. The patcher's own expansion outfits and hairstyles work as before. Every step was run on the B200 code under emulation (`tests/test_b200_outfit_pictures.py`); **not yet tested in a running game.**
  - **No frozen picture after alt-tab** (after B210; a port of the Virtual Families 1 Fun Patcher's #116): a maximized or full screen game window that comes back from the taskbar or an alt-tab no longer shows a frozen picture while the game plays on behind it. The game's own `SDL2.dll` (SDL 2.0.3, the same file as Virtual Families 1 and the Virtual Villagers games) reports such a window as maximized only, never as restored, so it never takes back the "minimized: draw nothing" mark; un-maximizing the window was the only way out. `vf2winrestore_b200.dll` watches the game's own window (a message hook on the game's thread) and, when a minimized window comes back maximized, first hands SDL the restore message later SDL versions send. It holds no game address and installs nothing unless `SDL2.dll` is 2.0.3 with the stock bytes at the three places it relies on. `tests/test_b200_window_restore.py` drives a real window with the game's own `SDL2.dll` on a private desktop, stock (frozen) and fixed (drawing), started directly and by the shipped `vf2outfits_b200.dll`; **not yet tested in a running game.**
  - **The mouse in full screen** (after B210; the same port): in full screen and in any window bigger than the game's 1024x768 picture (maximized or dragged larger) the mouse acts where the pointer is. The game's event pump asks `SDL_GetMouseState`, which SDL 2.0.3 answers in the window's pixels, not the picture's, so the game's pointer ran ahead of the hand, the right and bottom of the picture could not be reached and clicks landed on the wrong things. `vf2fsmouse_b200.dll` replaces the game's two import table entries `SDL_GetMouseState` (converted exactly as SDL converts its own mouse events, kept inside the picture) and `SDL_WarpMouseInWindow` (the reverse); no byte of the game or of `SDL2.dll` is written. An import table entry serves every caller, so it installs only when the executable's calls are exactly the ten `SDL_GetMouseState` calls and the one warp of the engine's own functions (`runtime/b200_fsmouse_sites.py`: the pump, `GetCursorPos`, the frame's pointer picture, the four that keep the pointer for the warp, the button test); each wants the picture's pixels and none converts the answer itself, so nothing is converted twice. Proved on all 32 B210 matrix executables; `tests/test_b200_fullscreen_mouse.py` runs the core executable's own event pump and `GetCursorPos` against a real window with the game's `SDL2.dll`, stock (window pixels) and fixed (the picture's pixel every time), and a changed `SDL2.dll` or one more caller installs nothing; **not yet tested in a running game.** Both DLLs are started by `vf2outfits_b200.dll` (no executable change: the matrix needs no rebuild for them) and are shipped in the Virtual Families 2 Patcher Files folder only while Fix Vanilla Game Bugs is on.
  - **The e-mail hint names the person** (after B212; the Virtual Families 1 Fun Patcher's #165 fixes the same bug): clicking the envelope that floats at the top right when an e-mail is waiting showed "Drag {him/her} to the computer to read message!" with its braces. That click (theMainScene::HandleMouseDown, nobody under the mouse, the envelope's `CFloatingAnim::PointOnAnimation(point, 1Eh)`) shows the line `eString_DropPeepForEmail` (71Fh) through `CDealerSay::Say(StringId, int)`, which copies it as it is; the game's own `CDealerSay::Say(StringId, name, EGender, name2)` fills such a line for a person, but this call does not use it. Now it says "Drag him to the computer to read message!", or her, for the family member you had selected before the click (the click itself clears the selection, so it is kept from the start of the click), else for the only family member at home (active, not gone to college or boarding school or moved out, alive, and not kept from a click by the byte +1BB50h: exactly the people `CheckForVillagerClick` lets the player click; a selected visitor never counts); with more than one at home and nobody selected it says "him/her" without the braces. With a person the game's own `Say(id, name, EGender, "")` shows the line, so a translation's own word ("Glissez-{le/la}") is filled by the game the same way; with nobody, each "{a/b}" in the line becomes "a/b" and any other brace is kept. `vf2mailhint_b200.dll` (`runtime/native/b200mailhint`; its pins `runtime/b200_mailhint_sites.py`, proved by `runtime/tools/gen_b200_mailhint_sites.py` and resolved on all 32 matrix executables of a current build and on the B201 and B210 cores) retargets two calls of that click: the `CheckForVillagerClick` call (a two-instruction thunk keeps the selection the click is about to clear) and the hint's `Say` call. `vf2outfits_b200.dll` starts it like the two SDL fixes; it is shipped only while Fix Vanilla Game Bugs is on. `tests/test_b200_mail_hint.py` runs the game's own click code, `CheckForVillagerClick`, `SetNoFocus`, both `Say` overloads and the game's string filler with the real DLL, and the shipped DLL's own install (`B200MailHint_Startup`), its roll back when a write fails and its refusal when a pin is missing. **Not yet tested in a running game.**
  - **A pickup takes only the item under the drop** (after B212; the owner, 2026-12-07, the Virtual Villagers 5 patcher's "mushroom pixel fix" for every game): a family member dropped on a yard collectible claims the first unclaimed one within 30 pixels (`CCollectableItem::GetNearbyCollectable`, distance squared below 0x384) and bends down for it, and only then does the pickup's `CCollectableItem::Carry` remove an item: the nearest of the same kind to the same feet point, searched up to 0xF4240 (1,000 pixels). So when the item under the drop was gone by then (it had just vanished, or someone else took it), another one of the same kind up to 1,000 pixels away vanished instead. Now Carry's bound (the `mov eax, 0F4240h` at +0x08, stock exe 0x41457B) is 0x384 while the `.vf2bugs` byte is 1: only an item within the drop's own reach can go, and a normal pickup is unchanged (its item was claimed within that reach, from the same point). The game's own autonomous pickups (`CCollectableItem::Find`) take only messes, which Carry never removes. `tests/test_exact_pickups.py` runs the real `Carry` (stock and patched object) under emulation: a twin within 1,000 pixels is taken by the stock code and survives the patched one, and a single pickup removes the same slot both ways. Needs the executables rebuilt; **not yet tested in a running game.**
  - **Three faults of the patcher's own rows** (from B221; done in memory by `vf2outfits_b200.dll`, so no new executables, and only while Fix Vanilla Game Bugs is on): **a full storage tray refuses an added outfit or hairstyle** with the game's own line, before the money is taken (the money was taken and nothing came); **a drop on the Exercise Bike, the Home Gym, yoga equipment or a ping-pong table** starts that behavior properly, so praise trains what they are doing and not what they did before; **a taken Spa Lounger, or someone interrupted while preparing a picnic or patio drinks,** no longer keeps others from what they could do. Each is all or none by itself: an executable whose code is not the known one is left as it is and `vf2outfits.log` says so (`runtime/b200_patchfix_sites.py`). Run under emulation on the published executables' own code (`tests/test_b200_patch_fixes.py`); **not yet tested in a running game.**
  - **A family has no scientists** (B222; done in memory by `vf2outfits_b200.dll`): picking up a collectible the family already has says "Collecting another item". The original game says "Collecting an item for the scientists", a line left over from Virtual Villagers. The new words go into the line's own override, so a translation of the line is shown as before (`tests/test_b200_patch_fixes.py`).
- **Full Names on the Details Screen** (on; needs Fix Vanilla Game Bugs; after B210; Virtual Families 1's patcher and the Virtual Villagers patcher fix the same bug): just opening a family member's Details screen could cut their name for good. Its name box ([scene+130h], made for 21 spaces of the window's Segoe32Bold: 147 pixels) is filled with the member's name (theVillagerScene::Activate, UpdateSelection), its draw (ldwTextControlImpl::Draw) deletes bytes from the end of an editable box's own text until it fits, and the screen copies the box back into the member when it closes and before another member is picked (GetText(local, 13h): 18 bytes, then CFamilyTree::ChangeName and strncpy 19h). So "Bartholomew Christopher" (275 pixels) lost its end and any name longer than 18 bytes was cut to 18. `vf2details_b200.dll` (`runtime/native/b200details`; its pins `runtime/b200_details_sites.py`, proved by `runtime/tools/gen_b200_details_sites.py` and resolved on all 32 B207 matrix executables) retargets those four calls: the box is made 228 pixels wide (the name plate of `VD_BG_2.jpg`, x 47..286), and, with no Unicode setting installed, its draw draws the whole name (centered as before when it fits, else from the box's left edge past its right edge, never with "..."; owner, 2026-12-07: "put the whole name in the details screen. i dont care if it overflows visually"), a fill puts the typing limit back to 18 bytes, and the copy back gives "" while the box holds the name it was given (the game then skips both copies). With a Unicode setting on, the Unicode text DLL already keeps the whole name (it hooks the box draw first); the box is made wider and the Unicode DLL is told it is the Details box (`B200Unicode_DrawWholeName`), so it draws the name whole too. The same DLL also retargets the Family Tree screen's three name draws (CFamilyTreeScene::DrawFamily: both parents' DrawString, each child's DrawStringCentered; owner, 2026-12-08: the last name on a new line below the first name): the first word and the rest of the name are drawn on two lines with the game's own draw, half a line (Segoe24Bold, 19 pixels) above and below where the one line was, so a child's second line stays above the next row's portrait; a short form is drawn as its whole name (`B200Unicode_WholeName`); a name with no space stays one line. `vf2outfits_b200.dll` (Fix Vanilla Game Bugs) starts it like the two SDL fixes; the patcher ships it only with both settings on. `tests/test_b200_details_names.py` runs the game's own scene and text box code with the real DLL. **Not live tested yet.** Since B220 the same DLL
  also draws the name and age at the bottom left of the house over its box's frame (the frame hid the end of the age;
  a name too long even for that ends in "...", never the age), keeps the bank window's "Approx. daily income from ..."
  inside the window the same way, and puts both lines of a child's name on the Family Tree screen below the portrait,
  on a slightly taller label. `tests/test_b200_details_names.py`.
- **Add visible mobile version purchases** - Brokerage Account, Food Club, Health Plan, and Lucky Rock rows under Special Upgrades.
- **Louder Pet Sounds** (`louder_pet_sounds`, on by default) - the game plays its pet sounds at full volume, but the 17
  files (9 dog, 5 cat, hamster, lizard, spider) are quiet. This swaps them for louder ones made from the game's own by
  `work/louder_pet_sounds.py`; unticking it puts the originals back. The turtle has no sound in this game.
- **Fraternal Twins/Triplets** (`fraternal_twins`, **off by default** and in Select All, Owner's Defaults ticks it,
  **needs Fix Vanilla Game Bugs**, DLL only) - the original game's twins and triplets are copies of the first baby
  (`CVillager::InitTwin`). With this on, twins are 50% identical and 50% fraternal; triplets 50% all identical, 25% two
  identical and one fraternal, 25% all fraternal. A fraternal baby is made by the first baby's own call again with a
  random sex, so it has its own sex, head, body, likes and dislikes from the same parents, and Skin Tones rolls its tone
  from the parents. The odds of twins and triplets do not change. `vf2twins_b200.dll`
  (`runtime\native\build_b200twins.bat`, started by `vf2outfits_b200.dll`) holds no game address and finds its places
  once by their own bytes, or does nothing. See `runtime/native/shared/fraternal_twins.h`, the same file as the Virtual
  Families 1 patcher's.
- **Change Sex and Gender Presentation** (`change_sex_and_gender`, a Main patch since the owner's answer of 2026-12-13, as in Virtual Families 1's
  patcher; **off by default** and in Select All, Owner's Defaults ticks it, as in the Virtual Villagers patcher, **needs Fix Vanilla Game Bugs** and, since the owner's answer of 2026-12-13, no Cheat Upgrades; **DLL only: no executable byte, no matrix rebuild for it**) -
  the Virtual Villagers patcher's Change sex and Gender presentation in Change Appearance (the Details screen's Upgrade
  Me!, with Details Screen Upgrades) and, with Cheat Upgrades, on the Story / Cheat Upgrades page. Change sex
  (Yes / No, No the default) writes the sex field (`CVillager +6A58h`) and the current generation's own peep entries
  (valid, slot, name); the head and body numbers, name, skills, career, marriage and parent records stay; a pregnant
  family member stays pregnant; babies follow the game's own rule (it reads the field; no gate added or removed). The
  birth sex and the presentation flag are kept in `Patcher\Save N\Gender.dat`, each change in `...\Sex Changes.txt`, and an "Appearance
  changed" record (How: Change sex) with the Family History log on; Up to 28 Children follows through
  `VvfpFamilyMemberSexChanged`, Skin Tones through its own `B200Skin_ToneOf` / `B200Skin_ToneGive`. Gender
  presentation splices the three draws that read the sex (DrawVillager, DrawDetailVillager, the Random Event
  picture) to read the drawn sex. `vf2gender_b200.dll` holds no game address (5 pins, `runtime/b200_looks_sites.py`,
  proved on the B209 core and all 32 B211 matrix executables by `runtime/tools/gen_b200_looks_sites.py`);
  `vf2outfits_b200.dll` (Fix Vanilla Game Bugs) starts it, and `vf2story_b200.dll` loads it too while Cheat Upgrades
  is on (switch `vf2gender.ini`); its startup installs once. **Not live tested.**

### Optional patches

**Choosing a set.** Above the list are the Virtual Villagers patcher's four buttons, each with a **?**:
**Select All Patches** (as the Virtual Villagers patcher's Select All: everything but Experimental, Skin Tones, Change
Sex and Gender Presentation, Content Notes, Content Filters and the Difficulty Sliders other than 0.1-10x Sickness Speed
and 0.1-10x Food Eaten, whose numbers it leaves as they are; Learning Skills Never Fails is ticked),
**Default Patches** (the defaults below, every Difficulty Slider back to 1x), **Owner's Defaults** (everything except Up to 28 Children, Content
Filters and Learning Skills Never Fails: every cheat and both invisible-furniture settings, the transparent
swap overriding the visible graphics; of the two text settings Render Unicode with In-Game Fonts, so Use
Unicode Font stays off) and **Deselect All Patches**. **Patch Selection
Settings...** opens a window with a search box and one tick box per patch; **Tick These** / **Untick These**
apply the chosen patches, ticking what each needs (or unticking what needs it) as a click does.

**Search patch names:** (above the patch list, as the Virtual Villagers Fun Patcher's search on each game's tab, with
its **?**): typing shows only the patches whose names hold the text, in any case. Only names are searched, never
descriptions; a heading with no matching patch is hidden with its note, and the list goes back to the top. Clearing
the box shows every patch again. Searching never ticks or unticks anything. Patch Selection Settings' search matches
the same way.

**Cheats are off by default** (owner, 2026-11-01: "anything that sets prices to 0 is DEFAULT OFF";
"Anything that makes villagers succeed in skills 100%, no failing, is DEFAULT off"; "Keep off by default: All
items show in flea market/outfits/hairstyles"): **Cheat Upgrades**, **Free and Guaranteed Cheats**, **All 36
Flea Market goods** and **All outfits and hairstyles always for sale**. Every content setting and every paid
upgrade stays on. B206: 43 settings, 37 on by default; the six off are those four, **Swap Invisible
Furniture Graphics with Transparent Graphics** (place the furniture first) and the Experimental **Up to 28
Children**. **No AI Icons** keeps its default, but it only reskins Cheat Upgrades rows, so it takes effect
(and the GUI ticks it) when Cheat Upgrades is ticked.
**Fixed with it:** in every B205-and-earlier executable built without Cheat Upgrades but with Mobile
Renovations, the store's House Renovations page listed only 10 of its 30 rows and Special Upgrades listed 30
rows where it has 10 (20 read past the end of the list). Both pages are right in B206.

B205's 41 settings (as in the final B204 rebuild): 39 arrived enabled and two arrived
off (**Swap Invisible Furniture Graphics with Transparent Graphics**, and the
Experimental **Up to 28 Children**). (The first B204 bundles: 39 settings, 37 on. B204 as first published: 36 on, with the Family History log off.) (B202 and B203: 38 settings, 36 on.) (B198 through B200: 36 settings, 35 on;
B201: 37 settings, 36 on; superseded.) The
`(on)` marks below are a reading aid on entries whose default has surprised
people, **not** an exhaustive index -- an unmarked entry is not thereby off.
Uncheck anything you do not want and click **Enable/Disable Patches** to
rebuild the modded folder without it.

**Gameplay and content**

- **The startup crash that once blocked this setting is fixed and shipped.** Builds up to and including B181 faulted a few seconds after launch, before reaching play, whenever **Add mobile furniture behaviors** was enabled, and earlier revisions of this README told you to leave the setting off. That no longer applies: the setting is **on by default** in the current release and the crash does not occur. The cause was a skipped register restore -- an injected branch jumped into a stock epilogue past the instruction that restores a saved register, so the following restores took the wrong stack slots and the villager pointer ended up in the wrong register. The fix adds that restore on the injected path, and was confirmed in a built game rather than only in source: the corrected executable ran with the setting enabled without faulting, while an unfixed build in the same install still faulted within seconds. **The old "leave this setting off" instruction is superseded and is recorded here only so the history stays legible.** See `docs/Transparency Log.txt` for the measurements.
- **Add mobile furniture behaviors** (on) - ported actions for genuine mobile furniture: weather-aware loungers, the Patio Umbrella and tables, Picnic Table, Birthday furniture, and the Holiday pieces. Ships 34 behavior maps and is gated by a one-byte `.vf2beh` runtime flag that is zero until the setting is enabled. Villagers choosing a Spa Lounger on their own also depends on it; dropping a villager on one gives the spa treatments with this setting on or off - see [Spa treatments](#spa-treatments). (Corrected 2026-12-29: this used to say the setting carries the treatments themselves.) The Picnic Table and Patio Table behaviours run. The meal and drinks did **not** appear on them in B181 and earlier: the two props are ids the desktop engine's prop array does not hold, so the state is tracked outside it and the draw had to be added from scratch. Four separate defects kept it from working and all four are now fixed in source -- the image descriptors were reserved but never populated, so the sprites could not be resolved at all; the draw hung off a call inside a per-prop branch, so it only ran while an unrelated stock prop was active; the position came from `info.point`, which is the tile a villager stands on rather than the table itself; and the draw used the `AddDecal` overload that has no bounds check. **Shipped in a built binary since B182, and partly confirmed in play.** The fixes have been through every matrix build since, so they are present in the released executables. The owner has since seen both props draw in play -- initially misaligned and behind the furniture -- and B189's playtest table records the **Patio drinks prop position as GOOD**. The **Picnic Table meal prop is confirmed in play too** (2026-09-24), so both props are now confirmed to draw. Since 2026-09-30 the props follow the mobile game's rule: while a picnic or drinks are ready, every picnic or patio table (visible or invisible) shows them, not only the table nearest the villager who prepared them; each table keeps its prop for up to 300 game seconds, and one table is cleared when the 240-second readiness ends. A child or a low-food drop on the Picnic Table now says "This person is too young!" / "Worried about food" like the Patio Table (it previously said "Playing in puddles", and the low-food refusal used an id that on PC belongs to an unrelated patcher-added string). Not yet confirmed in play.
- Playtest follow-up as of B183, kept for the record: the Exercise Bike and Home Gym venue handlers now apply their own labels even when the borrowed donor keeps its native label, while preserving the donor animation and duration. Spa receiving now uses the stock SleepNW/SleepNE strips after a short settle and walks to a small upward-adjusted target. The B183 generated executable was startup-smoke tested from its self-contained package for 15 seconds with zero new matching Windows Application Error/WER events. **All of it has since been confirmed in play.** The owner verified the Spa Lounger receiving pose against the furniture (the remaining spa defect closed in B191), and reports the Exercise Bike and Home Gym System working as described.
- **Use mobile sound assets** (on) - stages the 67 hash-pinned mobile behavior sounds and repoints the four PC WAV routes that must load OGG.
- **Add Holiday Ornaments collection** (on) - 12 yard collectibles, six Collections Chest pages, the Ornamentologist and six-family goals, Lucky Rock rarity odds, and The Collector offer/sell handling.
- **Add mobile-exclusive Random Events** (on) - all 25 authenticated mobile-exclusive Random Event records with their text and choice/result dialogs. Also restores the PC game's unused Virtual Scouts event as a random event: "OK" makes everyone celebrate and gives each villager +5 happiness; "What rats?" costs 100 food. The Power Failure event's "Take a chance" now has a 1 in 4 chance that "The food was not ok.", giving each villager a 15% chance of an upset stomach.
- **Add mobile room renovations** (on) - 15 verified mobile renovation images (5 Bathroom 1, 3 kitchen, 5 office, 2 workshop) at their exact room-map positions, plus their store icons and the five shower-curtain variants. Bathroom 2's own art is not here: it is AI-generated and ships under **2nd Bathroom Mobile-Style Renovations** instead, so that a player who declines the AI art still gets every genuine mobile renovation.
- **2nd Bathroom Mobile-Style Renovations (AI-Generated Art Warning)** (on) - AI-generated Bathroom 2 art, hand-edited, based on the Bathroom 1 mobile renovations. Labeled with an art warning in the GUI. **Requires Add mobile room renovations**: the Bathroom 2 renovations exist only in that executable, so the art is not installed while it is off.
- **Cheat Upgrades** (**off by default** since B206) - the cheat-only executable overlay, adding 43 Special Upgrade rows. Three of them (Force Successful Pregnancy, Anti-Spam Software Ownership, Rockhound Certificate Ownership) are listed only with **Free and Guaranteed Cheats** ticked too. See [Cheat Upgrades in detail](#cheat-upgrades-in-detail).
- **Free and Guaranteed Cheats** (`.vf2free`, **off by default**; new in B206) - unlocks exactly: the **Force Successful Pregnancy** row (the next try for a baby always passes its pregnancy roll), the **Anti-Spam Software Ownership** row ($0) and the **Rockhound Certificate Ownership** row ($0), all three on the Special Upgrades page of a Cheat Upgrades executable; and a **free Time Warp** in Time Controls. Unticked, those three rows are not listed and every other row is listed in the same order (the same store-page hooks as All 36 Flea Market goods answer the page; nothing in a save changes, so a Force Successful Pregnancy bought earlier stays armed). Emulated on branch builds (`tests/test_store_page_gates_exe.py`); **not live tested**.
- **All outfits and hairstyles always for sale** (`.vf2clth`, **off by default**; new in B206) - ticked, the Clothing and Hairstyles page lists every outfit and all 100 hairstyles (214 rows), as every earlier build did. Unticked, it is the original six rotating outfits (which already cover every base body) plus 6 rows drawn from the 100 hairstyles and 8 holiday outfits, keyed to the game's own outfit pick time, so they change when the six outfits do (every 4 game hours, a new family, or R). Items already bought keep working; nothing is saved. Emulated on branch builds; **not live tested**.

**Experimental rule changes** (each gated by its own one-byte runtime flag, which stays
zero until you enable the setting -- note the SETTINGS themselves ship enabled in the
release bundle, like almost everything else)

- **Allow Older Pregnancies** (`.vf2preg`) - normal fertility below 50, then a chance that tapers from 10% at 50 to a 0.1% floor at 69+; Next Generation also unlocks at 60 with a surviving child.
- **Allow Same-Sex Marriage** (no settings row; see [What's included](#whats-included)) - flips only the spawned candidate's gender field when the in-game **Marriage Candidates** Special Upgrade is Same sex (always) or Either (50% each); same-sex spouses keep native private romantic time and never become pregnant. **Corrected 2026-09-29:** listed here before as a `.vf2same` one-byte runtime flag. It is not one -- its state is a byte saved with the game, turned on and off by the Cheat Upgrades row.
- **Older Villager Mortality Curve** (`.vf2mort`) - replaces only the annual old-age death roll with a calibrated curve that accelerates past effective age 110. Active food groups still subtract 0-4 effective years. No hard maximum age.
- **Store Scroll Bar** (`.vf2scrl`) (on) - adds a scroll bar to the store.
- **All 36 Flea Market goods** (`.vf2flea`, an Optional patch; on by default in B204-B205, **off by
  default** since B206; new in the final B204 rebuild) - the store's Flea Market lists all 36 of its goods at all times, as every patched build before
  it did. This used to be
  built in; it is now one byte in the patched executable read by the two Flea Market hooks
  (`VF2GetExpandedFleaMarketCount` / `VF2GetExpandedFleaMarketItem`). Unticked, both hooks step aside and the
  Flea Market is the original game's: 5 of the 36 goods, picked at random, picked again the first time the
  page is opened more than 6 hours of real time after the last pick, and each good one to a pick (the
  game's own pick sets each listed good's stock to 1). While it is ticked **all 36 goods are always in
  stock** (the owner, 2026-10-27: "Make all 36 always in stock."), whatever count the original Flea
  Market left -- a good bought while it was unticked, or in a save first played without the patcher, is
  buyable again -- and that includes the 3 goods the game stocks only one of: the Towelette, the
  Anti-spam Software and the Rockhound Certificate (earlier patched builds sold each of those once).
  Buying one of them again is the game's own purchase: the Towelette and the Anti-spam Software go to
  the tray again, one more tray item each time like any good (with a full tray the game keeps the money
  and adds nothing, as for every good), and buying the Rockhound Certificate again leaves it owned: no
  second certificate, no extra goal or fossil. No goal counts any of the three. An owned Anti-spam
  Software (installed) or Rockhound Certificate still shows its owned checkmark while it can be
  bought again. The patcher's `GetNumAvailable` hook answers "in stock" and writes nothing, so the
  save's counts are kept and count again the moment the setting is unticked.
- **Render Unicode with In-Game Fonts** (`.vf2utxt`, Optional, **on by default**; new in B207, needs the
  B207 executables) and **Use Unicode Font (overrides in-game fonts)** (`.vf2ufnt`, Optional, **off by default**).
  The two cannot be on together: ticking one unticks the other in the GUI, Patch Selection Settings refuses Tick
  These with both chosen, the command line refuses `--enable` of both, and the
  bundle's settings say so (`"excludes"`). Both install the companion DLL `vf2unicode_b200.dll` (the second under
  the name `vf2unicodefont_b200.dll`, so each setting removes only its own files):
  - **what the game can show**: every Unicode character (U+0000..U+10FFFF, beyond U+FFFF too): accents,
    Latin Extended, Turkish ı İ ğ ş, Vietnamese, Greek, Cyrillic, CJK, Hangul, Cuneiform, symbols and emoji, in
    every text the game draws (names, dialogs, the store, events, tips): its four fonts (Segoe24, Segoe24Bold,
    Segoe32Bold, Segoe36Bold: the only fonts the game has) have ASCII and Latin-1; 2,123 more characters per font
    are **patcher-made** (`Virtual Families 2 Patcher Files\Unicode Text\<font>.png` + `.txt`, made at export
    from the original game's own font pictures: accented letters composed from the game's own letters and accents,
    the rest drawn in the fonts' own style), and anything else is drawn when first needed from the first Windows
    font that has it (Segoe UI, Segoe UI Historic, Segoe UI Symbol, Segoe UI Emoji, the CJK fonts, Nirmala UI,
    Ebrima ..., Noto if installed, then the bundled Noto Sans Cuneiform, Noto Serif Tangut, GNU Unifont and Last
    Resort, shipped in `Unicode Text\Fonts\` and loaded for the game only) at the game font's fitted size, on its
    baseline, with its weight and alpha levels; every assigned character of Unicode 18.0 is drawn by one of them
    (Last Resort shows a block symbol for a script no font has), and only unassigned code points and controls get
    a box. Emoji are drawn in full colour (Segoe UI Emoji, or Noto Color Emoji if installed, by Windows'
    Direct2D), never recoloured by the text's colour; a see-through text makes them see-through too. Without
    Direct2D they are drawn in one colour, the text's, as before. Arabic, Hebrew, the Indic scripts, Thai and the
    other scripts whose letters join or run right to left are drawn shaped and in reading order, a word or a phrase
    at a time, as Windows draws them. A translated or non-English text that would run off the screen is moved to
    the screen's edge, or cut with "…" when it is wider than the screen;
  - **typing**: the game's text boxes take every character the keyboard sends (accented keys, dead keys, Alt
    codes, an input method); the original game drops all of them (`CheckForEvents` only passes a one-byte
    `SDL_TEXTINPUT`). A character is added only if the whole name still fits the box; Backspace removes a whole
    character (an emoji with its skin tone too); copying a name to its save field never cuts inside a character;
  - **saves**: the names stay in their own fields. Each character is written by itself: a letter Windows-1252 has
    (ASCII, Latin-1, the euro and curly quotes) is its one byte, exactly as before (the original game and older tools
    show it), and any other character is UTF-8, in the same name (a name with an accented letter and a Japanese one
    keeps the accented letter as one byte); when those bytes would read back as different text, the whole name is
    UTF-8. Reading takes each valid UTF-8 sequence as its character and every other byte as a Windows-1252 letter,
    per sequence, so mixed names read right and older saves read as before. The one rule is
    `src/vf2_game_text.py`, which every patcher reader and writer uses (logs, Family Tree, Rename Family, Copy
    Player Slot, the tools). The original game shows UTF-8 names as odd letters (Ã© for é) and never crashes
    (`tests/test_vf2_game_text.py` runs its own drawing code over every byte);
  - **Use Unicode Font** draws every character, ASCII too, with the font chosen with **Unicode Font...** on the
    Tools tab (Segoe UI when none), then the same fallback for missing characters. Each game font keeps its line
    height, baseline (TA_BASELINE at Segoe UI's baseline) and weight; its size is fitted so "The quick brown fox
    jumps over the lazy dog 0123456789" is as wide as the game font draws it, within 60-130% of the fitted Segoe UI
    size (as VF1 v1.7), so screens keep their layout. The choice is
    `Virtual Families 2 Patcher Files\Unicode Font\Unicode Font.ini` `[UnicodeFont] Face=` / `File=` (UTF-16, any
    font name; a font file is copied into that folder and loaded with `AddFontResourceExW(FR_PRIVATE)`, for the
    game only); without it, `Face=` in `vf2unicodefont.ini`. Patching the same modded folder again keeps the
    `Unicode Font` folder.
  - Evidence: the game's own DrawString / DrawChars / GetWidth / GetHeight / GetNextJustifiedLine run under
    emulation give exactly what `src/vf2_game_text.py` gives for every single-byte text; the DLL's own C++ text
    rules equal the Python for thousands of texts; and the DLL's DrawString, run under emulation over the real B205
    executable, draws the same glyphs at the same places with the same pixels as the patcher; with Use Unicode
    Font (real GDI under emulation, `tests/test_unicode_font.py`) the same for Segoe UI, Comic Sans MS and Arial
    loaded from a font file, in all four fonts.
  - **characters beyond U+FFFF typed the Windows way** (an emoji or Cuneiform from an input method, the touch
    keyboard or `SendInput(KEYEVENTF_UNICODE)`): the game's SDL2.dll (2.0.3) makes text from each WM_KEYDOWN one
    UTF-16 unit at a time and sends the two halves as two text events (`ED A0..AF xx`, `ED B0..BF xx`); the DLL
    joins them into the one character and never types a half (`tests/sdl_surrogate_probe.c` shows the real
    SDL2.dll's events; `tests/test_b200_unicode_dll.py`).
  - **viewing never shortens a name**: the family member screen shows a member's name (char[25], up to 24 bytes)
    in an 18-byte box and on Done or choosing another member copies `GetText(buf, 13h)` (18 bytes) over the name, so
    the stock game would cut a longer name just by showing it. The DLL hooks `ldwTextControlImpl::SetText`; a text
    the game set and the player has not changed that does not fit is never cut (GetText gives an empty text, which
    those callers skip). Every screen with an editable box was checked (`tests/test_name_boxes.py`: the game's own
    screen code under emulation; player names, char[20], and the Family Tree note always fit).
  - **wide scripts fit**: a typed text is never wider than the widest text the stock game allows in that box (its
    limit in the font's widest plain letter); a wider character (a Cuneiform sign is up to five W wide) is refused.
    Name boxes scroll instead (below).
  - **names up to 1,200 bytes** (`docs/UNICODE_TEXT.md`, "One limit for every name box"): every name
    box (the slot menu's five names and New Player, the new family's name, a family member's name, adoption,
    dating) takes up to 1,200 bytes as stored (up to 1,200 plain letters, fewer when letters need more bytes), the
    limit shared with the other Fun Patchers (`NAME_BOX_BYTES` in `src/vf2_game_text.py`, written for the DLLs by
    `runtime/tools/gen_b200_name_limit.py`); there is no separate character cap, and the engine's own cap is 1,200
    (`SetCanEdit` clamps to `4B0h`). The
    save format is unchanged: a name that fits its field is stored as before, a longer one as a unique short form
    (its start + `...`, or `2...`, `3...`) and the whole name in
    `Patcher\Save <N>\Names.txt`. The game draws the whole name wherever
    it draws the short form (fitted with `…` where it would not fit); with both settings off the save loads and shows
    the short form. Rename Family, Copy Player Slot, Back Up / Restore Saves, the Family Tree Maker and the Family
    History reader use the Names file. Every `GetText` copy into a fixed buffer still gets at most the field's bytes
    (`tests/test_name_limit.py`: the game's own copy code under emulation with guard bytes, at 1,200 bytes).
- **Copy and Paste in Text Boxes** (`.vf2clip`, Optional, **on by default**; new after B206, needs the B207
  executables) - while you type in one of the game's text boxes: **Ctrl+V** or **Shift+Insert** pastes the
  clipboard at the end of the text, **Ctrl+C** or **Ctrl+Insert** copies the box's whole text, **Ctrl+X** cuts it.
  Line breaks and tabs in pasted text become a space each; other control characters and lone surrogates are left
  out; a paste stops at the box's own limit at whole characters (a name box: 1,200 bytes as stored, as
  typing counts them). With either Unicode text setting on any character
  is pasted (each through the box's own HandleKey, so the stored form and the width cap apply); with both off only
  the characters the original game's own fonts can draw (ASCII and Latin-1 from `¢` to `ÿ`; not the euro, curly
  quotes or the no-break space, which those fonts lack), one byte each, the rest left out. The keys do nothing anywhere else and never reach the game as letters.
  The companion DLL `vf2clip_b200.dll` is the Unicode text source built with `B200UNICODE_CLIP`
  (`build_b200unicode.bat clip`): it replaces only the SDL_PollEvent import slot. Evidence: `tests/test_clip_text_boxes.py`
  (the DLL with the game's own event manager and text box code under emulation, at the limit and one past it with
  guard bytes). Not live tested.
- **Title Screen Player Name Box** (`.vf2tbox`, Optional, **on by default**, on in Owner's Defaults; new after
  B206, needs the B207 executables) - on the title screen (Play / Start Over / Manage Games / Quit) the current
  player's name is drawn on a white box at **30% opacity**, so it reads on the picture behind it. The box is the
  name's own rectangle plus **8 pixels on every side**: the margin the game's own hint (tooltip) box keeps
  (`ldwHintControlImpl::Draw` draws its box 8 pixels out from its text rectangle). It is drawn every frame the name
  is drawn, before the name, with the game's own `ldwGameWindow::FillRect(rect, colour)` in white at alpha 4Dh
  (77/255; `Opacity=30` in `vf2titlebox.ini`), whose own blend turns every colour byte into `(old * 178 >> 8) + 76`. Where the text goes is worked out
  as `ldwTextControlImpl::Draw` does it, and the width comes from the game's own `ldwFont::GetWidth`, the entry both
  Unicode text settings hook, so long names and any script get a box their own size, with either Unicode setting
  or neither. The companion DLL `vf2titlebox_b200.dll` (`runtime/native/build_b200titlebox.bat`) replaces one
  pointer, theMenuScene's DrawScene vtable slot (found through RTTI): the game's DrawScene runs, then the box, then
  the game draws its controls, the name among them. No box while no name is shown; nothing is saved. Evidence:
  `tests/test_b200_title_name_box.py` (the real DLL and the game's own scene, text control, font and FillRect code
  drawing a title screen frame under emulation: only the box's pixels change, each exactly the game's 30% white
  blend; the name is drawn after it, unchanged; setting off = the stock frame). Not live tested.
- **Translations** (`.vf2trns`, Optional, **on by default**; new after B207) - play in another language.
  `vf2tr_b200.dll` (`runtime/native/b200tr`; one feature, one DLL) is loaded last, after the Unicode text DLLs.
  Every line of the game is a static record `{id, key*, text*, override*}` of one table that theStringManager's
  constructor indexes by id; the game's own `GetString` and its template filler `GetStringFromNameGenderTemplate`
  return a record's **override** when it is not 0, else its text (the game's own localisation hook, fed by an
  `sm.xml` it does not ship). The DLL sets the override of each translated line, so no code of the lookup changes.
  It holds no game address: it searches the live image for pinned runs (`runtime/b200_translations_sites.py`,
  proved by `runtime/tools/gen_b200_translations_sites.py`) and reads the table, its size and the index from them.
  It calls `theStringManager::Get()` first, because the constructor's last loop clears every override it did not
  fill itself. **Room:** a translation longer than the space the game copies it into is refused (English stays):
  `src/vf2_translation_limits.json` / `b200tr_limits.h` list, from the code of the 32 matrix executables, each line
  a `strncpy` copies (its count less one), each a `sprintf`, `strncat` or byte loop copies (its English length),
  and the lines handed to `sprintf` as a format (a plain `%` of a translation is handed on as `%%`); every line at
  most 1000 bytes. Whatever the scan could not tell is guarded at run time: the entries of the C runtime's `strncpy`
  and `sprintf` are replaced by a jmp to a guard (the stolen instructions run from a trampoline that is made
  `PAGE_EXECUTE_READWRITE` before any entry is written: a trampoline in a data section crashed B207 on the real game
  under DEP although emulation passed; `tests/test_b200_translations_dll.py` and
  `tests/test_trampolines_executable.py` read the source for it). Text is Windows-1252, or UTF-8 when the Unicode
  text DLL has installed its hooks (`B200Unicode_UnicodeTextActive()`, else its status block). Not yet seen in a
  running game.
  **The Translations window** (Tools tab, **Translations...**; `src/vf2_translations_window.py`, ported from the Virtual
  Families 1 Fun Patcher): the language the game uses (each by its own name; it is written into every modded copy's
  `Translation.ini`, so it applies at the next game start with no re-patching), **Make a translation** (the English
  template, `src/vf2_translation_strings.py`, and a two-column editor with the game's own font as a preview, protected
  placeholders and gender / plural selects), **Add translation file...** (button or drag and drop), **Export...**,
  **Delete...** (to the Windows Recycle Bin after one Yes/No; English is never deleted), a multi-select list,
  **Download from GitHub...** (this repository's public `translations/` folder, read-only, no login; only files
  `translation-record.yml` recorded as scanned clean in `translations/manifest.json`, each checked against its
  recorded SHA-256 and validated as data) and **Share on GitHub...** (the owner's confirmation text, the credit name typed by hand, never an email).
  Accepted translations ship in `<Patcher Files>\translations\vf2`; a "(TEST)" translation never does (and is never an
  error). Every other one must be listed clean in `translations/manifest.json` with exactly its SHA-256: a flagged,
  unscanned or since-changed file refuses the whole export before anything is written, naming every such file (as the
  Virtual Villagers Fun Patcher's release), and so does a missing or unreadable manifest.
  The patcher's own windows show the game's words in the chosen language where they draw the game's screen: the
  Upscaling tab's preview of the Details screen (`vf2_translations.game_text(id, english)`: a `strings/<id>` line by
  its id, never by its English, under vf2tr_b200.dll's rules; as the Virtual Villagers patcher's `display_text`).
- **Revive** (`.vf2rviv`, an Optional patch, **off by default**, ticked by Owner's Defaults and Select All, as the
  Virtual Villagers patcher's Revive Buried/Disappeared Villagers (owner 2026-12-08: "use the same defaults as vv";
  on by default until then); new after B209, **needs the
  executable rebuilt**) - the Special Upgrades row **Revive a Family Member** ($25,000; free with Free and Guaranteed
  Cheats; the price cheats apply) brings back a family member of the current generation who died, as the same
  person: name (and the Names file's whole name), sex, looks, parents, likes and dislikes, fertility and "Wants
  kids?"; moods and needs start fresh. Age: the age at death for a death before 20; 20 (400 age units) with the career,
  level and salary at death for a death at 20 or older (or an unknown age). One at a time in the game's own box
  (**Revive** / **Next**); nothing chosen, or no room, gives the money back. A child's own Family Tree entry is pointed
  at them again; a spouse whose partner remarried lives in the house outside the tree's records and is drawn under the
  current spouse on the game's own Family Tree screen (clicking them opens the game's person window). A revived
  grown-up of 20 with no career can have a baby when they are a parent of the generation.
  Only the dead (never divorced, away or evicted). The companion DLL `vf2revive_b200.dll` takes a snapshot at every
  death (the executable's `SetHealth` / `AdjustHealth` call it on the path that stores a cause of death) into the
  same per-save file as Add Earlier Deaths to Revive, rotated with the save; it holds no game address and patches no code. The
  Family History log gets a `Revived` record (Virtual Families 1's layout: Name, Age, Sex, Head, Body, Age at death, `How: Revive a Family Member`, Returned as, Family role, Generation; before 2026-12-03 an `Arrived` record with `How: Revived (Revive a Family Member)`, which every reader still reads as a revival). Emulated (the DLL in its
  harness, the executable's own health setters, the tree code on all 32 B209 executables); **not live tested**.
  See `docs/revive.md`; tests: `tests/test_b200_revive.py`.
- **Pick an Event** (`.vf2pkev`, an Optional patch, **on by default** and in Owner's Defaults; new after B210,
  **needs the executable rebuilt**) - a port of the Virtual Families 1 Fun Patcher's Pick an Event (#108, itself the
  Virtual Villagers patcher's Pick Island Event). The Special Upgrades row **Pick an Event** (item 0x15D, $2,000,
  Roll the Dice's price; free with Free and Guaranteed Cheats; the price cheats and the Prices slider apply; the Lucky
  Rock's icon) is listed only while the byte is 1. Buying it lists every Random Event of `CIslandEvents::mEventList`
  (events 1..0x60, and the added mobile events in an Island Events build), then More Events' added events, in one
  Windows dialog (the owner, 2026-12-07: "use vv's approach with the windows dialog!!!" and "put a cancel button for
  those too!!!!"; VV's Pick Island Event, VF1's PickEventProc): a list box on the left (both scroll bars; a letter
  typed jumps to the next title starting with it), the selected event's whole line and what happens when it is picked
  on the right, **Pick This Event** (OK; a double click too) and **Cancel**. Cancel, Esc or the window's X pick
  nothing: the money is given back exactly as when nothing was picked before. The dialog is built in memory by the
  executable (`VF2PickEventDialog`), modal over the game's window (the game leaves fullscreen while it is open, as the
  Story / Cheat Upgrades page does); its Windows calls are looked up by name in user32 / gdi32 / kernel32, so the
  executable imports nothing new. Its words are string table records (translated with the game's text: the title,
  the prompt, the two buttons, the notes), read as UTF-8 while the Unicode text DLL says so, else Windows-1252. The
  entries are the game's own title (`GetTitle`, vtable +08h) as the Family History log names it: `Popup Event: <title>`
  or `Email Event: <title>` (vtable +14h), a repeated title with ` (2)`. The picked event happens at once from the store, as Roll the Dice's
  does: `CIslandEvents::FireEvent(scene, false)` for a Popup Event, `FireEmailEvent(scene)` for an Email Event, so
  its dialog, choices, effects and the game's two event achievements are a natural event's. For that one call every
  other entry of `mEventList` is emptied and then put back, so FireEvent's own scan still asks the event's own
  `CanFire`; no code or vtable is written and nothing is forced. An event that can't happen now does not happen and
  the money is given back, as it is when no event is picked. The code is in the executable (`VF2PurchasePickEvent`,
  riding `VF2RemoveOwnedUpgrade` as Revive's purchase does); there is no companion DLL. The Family History log gets a
  `Pick an Event` record (`Cost`, the event) after the event's own `Random Event` record, through the Family History
  DLL's new `B200History_PickedEvent`. Evidence: `tests/test_b200_pick_event.py` (the generated code, the game's own
  objects: every one of the 96 events' `GetTitle` and e-mail flag is a plain return, FireEvent's scan, the B210
  matrix executables) and the emulated Family History record (`tests/b200_history_scenarios.py`); **not live tested**.
- **All Children Collect Together** (`.vf2coll`, an Optional patch, **off by default**, on in Owner's Defaults; new
  after B212, **needs the executable rebuilt**; the owner, 2026-12-07, for every Virtual Villagers and Virtual
  Families game; and 2026-12-11 / 12: "the item itself should visually still be able to be picked up by children as
  normal (stock game)", "No, never twice") - dropping a child on a yard collectible (not a mess) gives that child and
  every other child the player could drag right then one copy of it, at that instant.
  `CCollectable::ProcessNearbyCollectables` (theMainScene::DropVillager's only collectible call) starts the pickup
  with `NewBehavior(0x174 PickCollectable, kind)`, reached only for a yard collectible the person may take (a fossil
  without the Rock Hound Certificate, upgrade 0x10A, gets "Special training is needed" instead, so then nobody gets
  one); that call (stock exe 0x4138F6) is retargeted to `VF2CollectTogetherNewBehavior`, which makes the game's own
  call first, so the dropped child's pickup is unchanged. With the byte set, a child (age below 0x118 units, the
  game's 14 years) dropped, the dropped child first (also when no other child is there, as the Virtual Villagers
  patcher does; the owner, 2026-12-13), then each other child at home, alive, not
  in the hand and not held by the game (+1BB50h: `CheckForVillagerClick`'s own tests; the game has no age test for
  dragging or picking up) gets one copy through the game's own `CCollectable::Drop`, the call a carried collectible's
  drop makes: for a yard collectible that is the Collection branch of `CCollectableItem::Drop` (count + 1, the first
  copy's collection goals, a duplicate sold online for $5 / $15 / $50 with its selling goals), which reads no person
  and no position (only a mess's `Drop` puts a thing back on the ground). Each of the others with empty hands is then
  sent to the item as `CVillagerManager::MakeAllVillagersRunTo` sends people (`ForgetPlans`, `PlanToGo` at its two
  speeds) and bends down with `PickCollectable`'s own bend and sound and words; no `PlanToCarry`, so nothing is
  carried or taken from the yard, and an interrupted walk keeps the copy; a child already carrying something is
  credited only and keeps its load. Nothing is taken off the ground at the drop: the dropped child's own pickup takes
  the item, and more children can be dropped on it meanwhile. The item (its yard slot, kind, place and expiry) is kept
  with the children it credited. `CVillager::SetCarrying`'s `CCollectable::Carry` and `CCollectable::Drop` calls
  (their only callers) go to `VF2CollectTogetherCarry` / `VF2CollectTogetherPutDown`: a credited child's pickup of
  that item, or a credited child dropped on it again (claimed), marks its load paid, and a paid load gives nothing
  when it is put down, so nobody is paid twice for one item. A child the item did not credit gets the game's own
  pickup. The Family History log gets a `Collected Together` record per drop (who got one, which copy was new, what
  duplicates were sold for, `How: All Children Collect Together`) through the Family History DLL's new
  `B200History_CollectTogether`. Evidence: `tests/test_collect_together.py` (the hook in the game's own object, the
  helper compiled against stand-ins and run: each eligible child gets exactly one copy, nobody gets two, a second drop
  on the same item adds none, a credited load pays nothing) and the emulated Family History record; the helper's
  compiled tests for the 2026-12-12 change are not run yet; **not live tested**.
- **Custom Events**, **Content Filters** and **Content Notes** (`.vf2cuev`, three Optional patches: Custom Events **on
  by default**, Content Filters **off** (also in Owner's Defaults and Select All), Content Notes **on in Owner's
  Defaults only** (off in Select All), as in the Virtual Villagers patcher; new
  after B210, **needs the executable rebuilt**) - a port of the Virtual Families 1 Fun Patcher's (#113), itself the
  Virtual Villagers patcher's Custom Island Events, content filters and notes, and Scrolling Popups. Players write
  events in plain text files in the patcher's **Custom Events** folder (in "Virtual Families 2 Fun Patcher Files"; the
  one example file there is marked as an example and off); `src/vf2_custom_events.py` is Virtual Families 1's format,
  checks and compiler (a file works in both games, but for `Rename:`, `Adopt:` and `Child:`, which are Virtual Families 1's only): a title, text, up to 7 answers, weighted random outcomes and pages
  that branch (never in a loop), with only effects the game's own events or cheats already make (money, food and
  "set 0", happiness, health, energy, fed (lowering health stops at 1; `Version: 3` can also set each to 0-100, and `Health: set
  0` lets them die through the game's own SetHealth, kept out by F01 and F03), a runny nose, upset stomach or skin rash, a cure, a
  promotion, house mess, weeds, cleaning), plus the Virtual Villagers patcher's gender presentation: `Presentation:
  other` dresses the person in the other sex's style (the recorded sex stays) and `Presentation: own` brings their own
  style back, through vf2gender_b200.dll's `B200Gender_SetPresentation` (Change Sex and Gender Presentation; without
  that row the change is not made and the outcome says so; Content Filter F27 drops such an outcome). An outcome with
  `If: presentation available` comes only while that row is on, and another outcome of its choice comes otherwise.
  An event with either line has `Version: 2` under its `Event:` line, so an older patcher leaves it out instead of
  reading it wrongly. `Version: 3` (the owner, 2026-12: Virtual Villagers' choice of Popup or Email) allows `Kind:
  email` with `Subject:` and `From:`, 5 to 7 answers on a page, `Draw weight:` and `Natural: no`, and the effects
  `Sex change: yes` (as Change sex, with the same row, filter and `If:` as the presentation), `Like:`, `Dislike:`,
  `Age:` and `Hairstyle:` for the event's person, `Collectible:` and `Tray item:`. All of it is in the companion DLL,
  which finds the places it needs in the running game by their bytes, each exactly once
  (`runtime/b200_events_sites.py`, proved on every executable of the release); where one is not found, a picked e-mail
  is refused with its reason, and 5 to 7 answers come on two popups. An e-mail waits on the computer among the game's
  own letters and opens in the game's own e-mail look with its answers. An `Age:` change moves the age the game has
  lived through and a pregnancy's start with it. With More Events on, **My custom events also come by themselves**
  (the row's Settings... window, ticked at first; `--custom-events-natural on` on the command line, where it is off
  until set) puts the folder's events in More Events' own draw, each as likely as its draw weight (1 to 10,000).
  The patcher compiles the accepted ones into `Custom Events.dat` and, while
  Content Filters is on, the ticked filters into `Content Filters.ini`, both beside the companion DLL
  `vf2customevents_b200.dll`, which holds **no game address**: the Time Controls wrapper loads it while the `.vf2cuev`
  byte is 1 and hands it `VF2CustomEventsHost` (the event list, the members at home, a name, and one effect made of the
  cheats' own calls). The Special Upgrades row **Custom Events** (item 0x15E, Pick an Event's price and rules, the
  Lucky Rock's icon) opens the DLL's **Custom Event** editor first, as Virtual Villagers' Custom Island Event does
  (`B200CustomEvents_ChooseFor`, handed the price the store took): Event title and Description with live counters, **Popup** or **Email**, the
  answers (Answer, Outcome, Effect windows), **Family member in the picture:** (Random or someone at home, kept in
  memory for that queued event), **Not in this game...** (a scrolling list of what VV's events can do that this game
  cannot, and why), **From the library...**, a **?** help, **Queue event** (the default) and Cancel. What was typed is
  kept between openings until it is queued. Queue event and the library's Play This Event check in VV's order: the
  Content Filters (a refusal), the risk question ("Custom Event: do at your own risk", Cancel the default, on top), then
  the price question ("Do you want to buy Custom Event for $N?"); any No ends the purchase, gives the money back and
  is logged with its reason. Queued, "Your custom event is on its way." (`B200CustomEvents_Said`); given back, "Your
  $N was given back.", also when a queued event cannot happen when due. The picked event plays once the store is
  closed, in the DLL's popups, whose text scrolls; its Family History record names the choices by their button words
  ("Choice: Dance, then Sing" on pages). The library window (a read-only "Not offered:" note above the list, a
  read-only scrolling description of the selected event; Write a New Event..., Edit..., Delete, Play This Event and
  Cancel) opens a writer (title with a live counter, text, 0-4 answers), an answer window (1-8 weighted outcomes) and
  an outcome window (result text, 0-16 effects), each with OK and Cancel, checked by exactly `vf2_custom_events.py`'s
  rules. Written events have one page and are saved in the compiled line format to
  `Documents\LDW\<the game>\Patcher\Events\Written.dat` (outside the folder
  patching rewrites; a temporary file then a replace). Delete asks first (No the default) and copies the file to
  `Written Events.dat.before delete.bak` (over any older copy) before deleting. An event written in the game
  happens only when picked, and the game's own events keep their odds among themselves. Content Filters (the Virtual Villagers patcher's 28, ticked in the row's
  Settings... window) also keep 13 of the game's 96 events out (their `mEventList` entries emptied once at start; the
  game's scan skips them), and drop the custom events and outcomes that touch them. Content Notes start a custom event
  that can show a noted subject with "Content note: ...". Tests: `tests/test_b200_custom_events.py`,
  `test_custom_events_v3.py`, `test_custom_events_email.py`, `test_custom_events_answers.py`,
  `test_custom_events_natural.py`, `test_vf2_sex_change_effect.py` and `test_vf2_new_event_effects.py`; **not live
  tested**.
- **Difficulty Sliders** (`.vf2sldr`, eleven Optional patches, **off by default**, all ticked by Owner's Defaults and
  never by Select All Patches or Enable all Optional Content; new after B210, **needs the executable rebuilt**; the
  owner split Event and Collectible Frequency in two on 2026-12-03, which adds an eleventh word, so **executables
  built before that split must be rebuilt** before Collectible Frequency does anything) - eleven
  sliders, as in the Virtual Villagers patcher: ten 0.1x-10x multipliers and a 1-11% bank interest rate. Each row has a **Settings...** button beside its "?": a
  window with a track (logarithmic, its ends read -10 and 10, 1 in the middle) and a number box (2 is double, 0.5 or
  -2 is half), saved in `patcher_local_settings.json` under `"difficulty_sliders"` as `<key>_multiplier`
  (`interest_rate_percent` for the bank). 1x is the normal game; **Default Patches**
  puts every number back to 1 and **Owner's Defaults** sets the owner's numbers. The rows, their numbers in Owner's
  Defaults and what each does:

  | Row (setting id) | Owner's Defaults | What it multiplies (the hooked game code) |
  | --- | --- | --- |
  | 0.1-10x Prices (`prices_slider`) | 2x | every store price, after Food Club, the Health Plan, sales and the 2x/5x/100x price cheats (`CalcPrice`'s two returns, through `VF2ApplyPriceMultiplier`); rounded to the dollar, never below $1 for an item that costs something; the Time Controls' Time Warp button charges the same (`CalcPrice`) |
  | 0.1-10x Sickness Speed (`sickness_slider`) | 2x | a healthy family member's chance to catch a symptom or infection (`UpdateDisease`'s rand(1000) < chance) |
  | 0.1-10x Food Eaten (`food_eaten_slider`) | 2x | the food each meal and each bit of waste takes (the upkeep's two -3s and `ProcessCurrentPlan`'s meal) |
  | 0.1-10x Career Progress Speed (`career_progress_slider`) | 1x | how far each job done (and each career boost) moves the promotion bar (every call of `AdvanceCareer`) |
  | 0.1-10x Salary Payouts (`salary_slider`) | 0.5x | the salary paid every 3 age units and the pay per job done, at every level |
  | 1-11% Bank Interest Rate (`bank_interest_rate`, a whole percent, not a multiplier) | 1% | the family's daily rate while their saved rate is still the game's untouched 10% (no Brokerage Account bought): every call of `UpdateInterest` and the Bank window (`CBankingDlg`'s constructor) use it, and the Brokerage Account climbs from it (+2% a purchase up to 11%, then 1% again, as in the game); the saved rate is never changed, so unticking gives the game's 10% back |
  | 0.1-10x Food Gained per Food Source (`food_gain_slider`) | 1x | every food gain: groceries, Food Club deliveries and top-ups, events, the food cheats' + 100 and + 10,000 (`VF2FoodAdjustAndAward`, which every `CFoodStore::Adjust` already passes through; their Max sets food to 2,147,483,647 whatever the slider) |
  | 0.1-10x Age Timer Speed (`age_speed_slider`) | 1x | the family's age clock (`AllVillagersTimeflowUpkeep`'s seconds since each villager's stamp), so ageing, needs, pay and pregnancy; the game's own catch-up caps and pause rule still apply after it |
  | 0.1-10x Skill/Career Practice Success (`skill_success_slider`) | 1x | each job's success chance (`ChanceOfCareerSuccess`'s rand(160) < 10 x (level + 9)), never above every time |
  | 0.1-10x Event Frequency (`event_frequency_slider`, word 9) | 4x | Random Events, e-mail and pop-up (the next check, now + 3,600 game s, three places in `UpdateScene`) |
  | 0.1-10x Collectible Frequency (`collectible_frequency_slider`, word 10) | 1x | collectibles (`CCollectableItem::Update`'s rand(6,600 or 3,300) < 3) |

  Event Frequency keeps the old single slider's row, word and keys. A `patcher_local_settings.json` written before
  the split (only `event_frequency_multiplier`) gives that number to Collectible Frequency too, so nothing changes
  for that player; the next save writes both.

  How: every patched executable carries the hooks, dormant, and a `.vf2sldr` section of eleven 32-bit words (the
  multiplier in tenths, 10 = 1x; the bank's word is a whole percent, 10 = the game's 10%). A ticked row's word is written by the patcher with the chosen number (a value
  record per slider in the manifest; an unticked row stays 10). Only call targets change in the game's objects
  (relocations retargeted to the hooks), never an instruction byte, so every companion DLL's pins still match. The
  sliders multiply after the game's own rules, items and cheats. A hooked roll is the game's own single `GetRandom`
  call, passed on: the game's rand() is drawn exactly as often as in the normal game; any extra chance (rounding 0.5x
  of 3 food to 1 or 2, a fractional interval) comes from the hooks' own xorshift numbers. The same hooks run in the
  catch-up after time away and in the store's time skip. Command line: `--prices-multiplier 2` and so on (one per
  row, used only while it is enabled). Time Controls' Time Warp button charges the store's own price, after the
  price cheats and the slider (the DLL asks `CalcPrice`). Known gap: food the mobile events add themselves would
  bypass Food Gained (only a loss exists there today). Tested: the arithmetic, the compiled hooks (rand() counted), the object
  patching (no code byte changes), the patcher's value records; **not live tested**. Code:
  `src/vf2_difficulty_sliders.py`, `patch_difficulty_sliders` in `work/patch_mobile_furniture_pack.py`; tests:
  `tests/test_difficulty_sliders.py`.
- **Difficulty presets: Easy / Normal / Hard** (owner 2026-12-03; patcher window only, nothing new in the game) - a
  "Difficulty:" line with Easy, Normal and Hard buttons and a "?" just above the first Difficulty Slider row. Each
  sets all eleven sliders' numbers at once (saved as the Settings... windows save them) and ticks exactly the sliders
  whose number is not the normal 1x (the bank's 10%); Normal puts every number back and unticks all eleven. Owner's
  Defaults is separate and unchanged. The numbers are the owner's approved ones (2026-12-03)
  (`PRESETS` in `src/vf2_difficulty_sliders.py`):

  | Slider | Easy | Normal | Hard |
  | --- | --- | --- | --- |
  | Prices | 0.5x | 1x | 2x |
  | Sickness Speed | 0.5x | 1x | 2x |
  | Food Eaten | 0.5x | 1x | 2x |
  | Career Progress Speed | 2x | 1x | 0.5x |
  | Salary Payouts | 2x | 1x | 0.5x |
  | Bank Interest Rate | 11% | 10% | 5% |
  | Food Gained per Food Source | 2x | 1x | 0.5x |
  | Age Timer Speed | 1x | 1x | 1x |
  | Skill/Career Practice Success | 2x | 1x | 0.5x |
  | Event Frequency | 1x | 1x | 1x |
  | Collectible Frequency | 1x | 1x | 1x |

  Tests: `tests/test_difficulty_presets.py`.
- **Learning Skills Never Fails** (`learning_skills_never_fails`, an Optional patch, **off by default** and off in
  Default Patches and Owner's Defaults, ticked by Select All Patches, as in the Virtual Villagers patcher; owner
  2026-12-03 and 2026-12-08) -
  every piece of career work succeeds: `ChanceOfCareerSuccess`'s rand(160) < 10 x (level + 9) always passes. No new
  game code: while it is ticked the patcher writes the Skill/Career Practice Success slider's `.vf2sldr` word as 10x
  (100 tenths; (10 x 159 + 9) / 100 = 16, below the lowest threshold, 90), even with that slider's row unticked, so
  **no executable rebuild is needed**. It wins over the slider: the slider's own number is not used while it is
  ticked. The row is offered whenever the bundle has the slider's value record. Tests:
  `tests/test_difficulty_presets.py`.
- **Keep the Game's Own Log (ldwLog.txt)** (`.vf2glog`, an Optional patch, **on by default** and in Owner's Defaults;
  new after B210, **needs the executable rebuilt**) - a port of the Virtual Families 1 Fun Patcher's KeepGameLog
  (itself the Virtual Villagers patcher's VVFP Game Log.dll). The game's engine log, `ldwLog.txt` in its save folder
  (`Documents\LDW\<exe name>`), is written by `ldwLog::WriteLine` (ldwLog.obj; seven calls: a missing font
  picture, a missing graphic, a missing sound, the string table twice, the seconds timer and a blocked walk), which
  opens the file `"wt"` (the append byte its constructor clears is never set), so every start erased the last run's
  lines, and writes through a C buffer. The companion DLL `vf2gamelog_b200.dll` (`runtime/native/b200gamelog`,
  `build_b200gamelog.bat`) is loaded first of all the companion DLLs by the same theGame::Init wrapper and gets the
  address of the game's own `WriteLine` in a host table (`/alternatename`; the DLL holds no game address). It checks
  the function's first 37 bytes (the two relocated fields wildcards) and writes `jmp` + `nop` over its first 6
  (`push ebp; mov ebp, esp; sub esp, 30h`); its own writer appends, writes each line at once, marks each start
  (`---- Game started ----`), writes a repeated line once a minute with its count, at most 1,000 lines a minute,
  and at 4 MiB renames the file `ldwLog <n>.txt` and starts a new one; nothing is ever deleted. Any check that
  fails installs nothing (the game's own writer runs). Evidence: `tests/test_b200_game_log.py` (the vanilla
  object's bytes and relocations, the seven calls, the writer once in every B210 matrix executable with its seven
  calls, and the DLL's own source in a harness running every rule); **not live tested**.
- **R Refreshes the Store** (`.vf2rfsh`, an Optional patch and a cheat, **on by default**; new in the final
  B204 rebuild) - in the store, press **R** (or Shift+R) to pick the store's random items again, the
  game's own way and with the game's own odds:
  - on the **Clothing and Hairstyles** page, the six stock outfits (Discount, Department and Designer, male
    and female) are picked again with the game's own forced pick, `CInventoryManager::MaybeUpdateOutfits(true)`,
    the one the game makes for a new family; the next timed pick moves to 4 hours of game time later, as after
    any pick. With **All outfits and hairstyles always for sale** unticked the 6 rotating hairstyle and
    holiday rows change with it; ticked, every hairstyle is listed, so they stay. An outfit already bought keeps its own
    look: the store copies the pick into the purchase, and R changes only the store's rows;
  - on the **Flea Market** page, always: the game's own pick (`MaybeUpdateRotatingItems`) happens now,
    5 new goods with the game's own stock rules, and the next one 6 hours of real time later. R always
    redraws; with **All 36 Flea Market goods** ticked you won't see a change in the Flea Market
    list: all 36 stay listed, and every one of them reads as in stock whatever count the pick left (the
    pick sets each good's stock to 1, a purchase to 0), so nothing sells out. Untick it later and the stock
    page shows the latest pick's 5 goods with their stock counts;
  - nowhere else: not on any other store page, not On Sale, not outside the store, and not while a box
    (the buy box, the bank, a message, Redeem Credit) is open, because every store box takes the keys
    first. The store screen has no text box, so typing never triggers it.
  A companion DLL (`vf2refresh_b200.dll`) in the Virtual Families 2 Patcher Files folder does the work: it
  replaces one pointer, the store screen's own key handler (found through the game's type information;
  the other screens that share the stock handler keep theirs), and every other key still reaches the game.
  The save gets only what the game itself saves for its own pick. With the setting off the DLL is not
  installed and the executable never loads it. **Not live tested yet**: proved by emulating the built
  executable and the real DLL (see `tests/test_b200_store_refresh.py`).
- **Add the Red Ball** (an Optional patch, **on by default**; needs **Fix Vanilla Game Bugs**; added after B211,
  not yet in a release) - brings back Virtual Families 1's red **Ball**. Virtual Families 2 still has all of it:
  the picture in the tray, its shadow, the item's $10 price and stock of one, and the code that throws it,
  bounces it, picks it up and keeps it in the save; only its store never lists it, and its store text was left
  as the placeholder "Long Descrption". With this setting the Ball is the first row of the store's **Flea
  Market** page (with or without **All 36 Flea Market goods**), at the game's own $10 (the price sliders and
  cheats count). Buy it once; it goes to the tray, and the row then shows the checkmark. Drag it out of the
  tray and let go to throw it; click it to pick it up again. It never wears out. Its store text is new and
  translatable. A companion DLL (`vf2ball_b200.dll`, `runtime\native\build_b200ball.bat`), started by
  Fix Vanilla Game Bugs' `vf2outfits_b200.dll` when it is present, does the work: it holds no game address
  (it finds the store's two Flea Market list functions by their bytes and replaces the call each makes first,
  so the Ball comes before the page's own goods), and it fills the game's own empty override of the Ball's
  text line. No executable, save or game data file changes, so the setting needs no executable rebuild. The
  research (Virtual Families 1's and 2's addresses) is in `docs/RED_BALL.md`. **Not live tested yet**: the
  DLL's two functions run against stand-ins in `runtime\native\b200ball\ball_harness.c`, and
  `runtime/tools/gen_b200_ball_sites.py` proves the bytes in all 32 B211 executables
  (`tests/test_b200_red_ball.py`).
- **Details Screen Upgrades** (an Optional patch, **on by default**; needs **Fix Vanilla Game Bugs**; added after
  B211, not yet in a release) - the Details screen's **Upgrade Me!** button opens the Virtual Villagers patcher's
  **Villager Upgrades** window for the family member shown: **Grant Youth (-35 years, min age 5; grown-ups min 18)**
  for $50,000 (a grown-up, 18 or older or with a career or a baby on the way, is never made younger than 18), **Grant
  Running** for $40,000 (running joins their Likes; a Running dislike is removed), **Set Age to 18** for $50,000,
  **Change Appearance** for $5,000 (head and body with live pictures from the game's own art; sex, gender
  presentation and skin tone free, with Change Sex and Gender Presentation and Skin Tones; Reset to original with
  Original Looks; VV's **Head by hair color** buttons, Black, Brown, Red / Ginger, Blonde and Other, pick a head
  with that hair), **Choose Time Skip Amount ($N)...** (the owner's placement, 2026-12-11: Time Controls' own
  time skip for the whole family, at the Time Warp's price; grayed out without Time Controls), and **Upgrade Me!
  (the store)**, the game's own page as before. The first four rows have VV's picture beside them and VV's checkmark
  badge, which VV shows only on an owned doubler, so it stays hidden here: the icons are VV's own, byte for byte
  (`runtime/native/b200upgrades/origins`, built in by `b200upgrades.rc`; `data/origins_icons_source.json`). Under
  "For the whole family:" (the owner, 2026-12-13: VV's Tech screen rows) come **Grant Running to All Family Members**
  ($1,000,000: VV2's ApplyVV2RunningToAll, every living family member's Running dislike removed and the like given
  where a like place is free) and **All Family Members are Exactly 18** ($1,000,000: VV2's ApplyVV2AgeToAll), paid
  once and only when someone changed, with VV2's result words, and **Change Appearance for All** ($450,000: VV2's
  dialog 214 without its masks: for men and for women a Body and a Head cycler, each with "No change" first, and a
  Head look row (Leave as is / Auto / Young / Old / Random); the family-wide Heads (Off / Random / All Black / Brown /
  Red / Ginger / Blonde / Other Hair, by Change Appearance's hair groups) and Bodies (Off / Random); the Skin tone list;
  Undo changes and Reset to original. VV's price question first; OK plans every living family member's look, warns
  once about head genetics and pays once, only when someone's head, body or head look changed; a skin tone alone is
  free. It writes only through the looks writers Change Appearance uses (the record with Original Looks' patcher
  change, the Family Tree, Revive's heir and Last Names; Head Look's file; Skin Tones' file), no file of its own; one
  Family History record for each family member changed and one for the purchase). Below them come the
  **Money Doubler** and the **Food Doubler** ($500,000 each; the owner, 2026-12-13: VV's Tech and Food Point Doublers,
  with VV's pictures 104 and 105, VV's words and VV's checkmark while owned). The Money Doubler doubles every salary
  payment (the hourly salary and the pay for a job done, a career event's too, after the 4 Salary Payouts slider); the
  Food Doubler doubles the food of each grocery bag put in the kitchen and of the School Fund-raiser (before the Food
  Gained slider). Purchases, cheats, other events, the Food Club and every loss are never doubled. Owned, the row says
  Remove, which asks first ("Remove Food Doubler? It is not refunded, and you can buy it again later."), as in the
  Virtual Families 1 patcher. The DLL does the doubling itself, so no new executable is needed: it takes the game's two
  salary calls and its two food source calls, all or none, and goes on to the routine each one called. A new family or
  Start Over owns neither (`theGameState::Init`'s reset, the fifth call). What the family owns is kept per save in
  `Virtual Families 2 Patcher Data\Doublers\Virtual Families 2<N>.ldw.dat` (48 bytes, checksummed, tied to that save;
  the game's backup save, slot + 20, gets the previous file; a save without a Doubler writes none), read back after
  each load; Copy, Move, Rename and Delete Player Slot and Back Up / Restore Saves carry it as the other per-save
  files. A game without that code refuses them ("The Doublers do not work with this version of the game."), and
  `vf2upgrades.log` beside the DLL says so. Choose Time Skip Amount comes last. Each row asks first and is paid
  only when OK changes something; every change goes to the Family History log. A companion DLL
  (`vf2upgrades_b200.dll`, `runtime\native\build_b200upgrades.bat`), started by Fix Vanilla Game Bugs'
  `vf2outfits_b200.dll`, holds no game address (it finds the button's code by its bytes and retargets its sound
  call). No executable, save or game data file changes. Details and the open decisions: `docs/DETAILS_UPGRADES.md`.
  **Not live tested yet** (`tests/test_b200_details_upgrades.py` runs the real DLL in a harness).
- **Time Controls** (`.vf2time`, an Optional patch, **on by default**; since B201) - a Time Controls button
  on the game's Settings screen opens a window to pause and resume, pick Slow, Normal, Fast, 5x or 10x, and
  Time Warp everyone at home by +3 years. **Choose Time Skip Amount (price)...** (ported from Virtual
  Villagers' Story/Cheat Upgrades, made the same as VV's and Virtual Families 1's on 2026-12-11; also a row in
  the Details screen's Upgrade Me! window, with Details Screen Upgrades) asks "How many years to skip? (1-72)" (VV's box: 1 typed and selected),
  then VV's price question (OK / Cancel), and runs the years as the window's own Time Warps of at most 3 years
  each. As in Virtual Villagers it is refused while the game is paused, while a skip or a Time Warp is under
  way ("Not right now") and when nobody at home can move forward, before anything is asked; too little money
  is said after the question ("Not enough money"). No step (the first included) lands while the game is
  paused, one of the game's own dialogs is up (an event, an e-mail, a question, a store box, a tutorial tip)
  or another screen such as the store is shown: each step waits until the game has run, clear of all that,
  for about a second. It costs the store's Time Warp price once, on the first step (free with Free and
  Guaranteed Cheats); money spent before the first step stops it with a message and no charge. It survives a
  quit: every save writes the paid skip under way to `Patcher\Save <N>\Time Skip.dat`
  (Move and Delete Player Slot take it with the slot; Copy Player Slot leaves it out and says so),
  and loading the same family goes on with the rest without paying again (another family drops it). A closing
  "Time Skip" notice says how many years have passed; the Family History log has a "Time Skip" record when it
  starts and ends, and every step's "Time Warp" record says "Changed by: Choose Time Skip Amount (years X to Y
  of N)". **The Time Warp costs the same as the store's own Time Warp**
  (owner decision 2026-11-01; free in releases up to B205): the companion DLL (`vf2time_b200.dll`) reads the
  store's price of its Time Warp item from the game when you click it (`CScrollingStoreScene::CalcPrice`,
  the store's own price code, so the price cheats and 0.1-10x Prices count; $2,000 in the game's table) and
  pays it the way a store purchase pays. A family with less money is told so and nothing changes (no money, no ageing); nothing is paid if
  nobody at home can age. With **Free and Guaranteed Cheats** ticked (the executable's 1-byte `.vf2free`
  section holds 1) it is free; an executable without that section charges. Pause and the speeds are
  unchanged. The Settings screen's own Pause Game Yes/No boxes (owner, 2026-12-07: "why is the pause button
  blank when i change time controls"): the stock draw (theOptionsDialog slot 13) ticks a box only at normal
  speed (10) or paused (999 and up), so at Slow, Fast, 5x or 10x both boxes were blank. The DLL wraps that
  draw so it sees normal speed for the frame (No is ticked: the game is not paused), and wraps the mouse
  handler (slot 1) so clicking No at a Time Controls speed resumes that speed instead of dropping to normal.
  **Not live tested**: proved by emulating the built executables with the real DLL and the
  game's own price and money code (see `tests/test_b200_time_controls.py`).
- **Up to 28 Children** (`.vf2kids`, in the patcher's own **Experimental** section (red heading, under Optional Patches, with the warning "Experimental: not yet tested in a running game. Back up your saves before using it."), off by default; Enable All and `--enable-all` leave it off, so it is only ever ticked deliberately; added after B201, not yet in a release) - one
  generation may have up to 28 children instead of 6. Only the first 6 appear in the Family Tree, as
  before; every child, the 7th to the 28th included, can be chosen to inherit the house in Next
  Generation. Twins and triplets never take a family past 28: with 27 children a twin or triplet
  pregnancy has one baby, with 26 a triplet pregnancy has two, at 28 no more babies come, and the
  normal twin and triplet chances are unchanged while there is room. Children 7 to 28 are remembered in
  a small file beside each save (`Patcher\Save <N>\Children.dat` in the save folder); the
  save file itself is not changed. Virtual Families 2 natively keeps up to 6 children per generation in its Family Tree, and a household holds at most 30 villagers (2 parents and 28 children). This patch keeps children 7 to 28 in a separate file beside the save, so they never overwrite Family Tree entries; storing more than 6 children in the Family Tree itself would overwrite its entries and glitch the game. Experimental: not yet tested in a running game. Back up your saves before using it. A companion DLL
  (`vf2kids_b200.dll`) in the Virtual Families 2 Patcher Files folder does the work; with the setting
  off it is not installed and the executable never loads it. **Not live tested yet** -- see
  `docs/b200-up-to-28-children.md` for the evidence and what is not covered.
- **Skin Tones** (`.vf2skin`; an Optional patch, **off by default** for players and in Select All, ticked by Owner's
  Defaults (owner, 2026-11-28 and 2026-12-08, the same as the Virtual Villagers patcher); B210 held it, the next release offers it
  again): every family member has one of eleven skin tones, Default/Base Game (the game's own skin) first, then S1
  Porcelain, S2 Fair, S3 Light golden, S4 Light olive, S5 Copper, S6 Warm brown, S7 Medium brown, S8 Deep brown, S9
  Dark and S10 Ebony (the Virtual Villagers patcher's eleven, 2026-12-04), drawn on all bare skin in the
  house, the portraits, event pop-ups, the Family Tree and the menu's family, and on the babies a mother holds. The
  tones look exactly like the Virtual Villagers patcher's final ones (2026-11-29/30): its colours, its recolour of
  each row of a sheet (the art's own shading kept, never ashy) and its sheen on the lit half of the skin, number for
  number (the DLL is tested against that patcher's own Python, worst difference 0); Porcelain is #fbe3d7, shaded
  like every other tone, with pink #f2cfcf shadows only. The row starts with a red **IMPORTANT** line pointing at its **Settings...**
  window, which has the **Preferred skin tone**: No preference, or one of the eleven that about 4 in 5 randomly made
  family members get (founders, arrivals, spouses, candidates, the family the first time); and **Random
  inheritance**, a tick with its **Chance of random skin tone** slider (1-100): that share of babies get any of the
  eleven, the rest inherit from their parents by the head rule on the scale. Default Patches: No preference, Random
  inheritance off; Owner's Defaults: No preference, Random inheritance on at 50. Its "?" shows the ten tones on a
  woman and a man, made at run time from your own game's pictures. Change tones with Tools > Skin Tones... while the
  game is closed (free; Reset to birth tone puts the birth tone back); a newborn's Birth record notes its tone. The tones live beside each save (Patcher\Save <N>\Skin Tones.dat). The masks are black and white shapes; the DLL also takes soft (8-bit grey) masks the Virtual
  Villagers way. Design and evidence: docs/SKIN_TONES.md. Not yet tested in a running game.
- **Sharp Full Screen Picture (AI 4K Filter)** (an Optional patch, **off by default** for players (the owner, 2026-12-08:
  "Turn the 4k filter off in defaults and in owners defaults for all games please"), **on in Owner's Defaults** with
  the AI 4K Filter at Strength 50 and black bars (2026-12-09: "ok when you do the final release and any updates in place = 50% strength 4k filter."), ticked by Select All; needs Fix Vanilla Game Bugs, whose vf2outfits_b200.dll
  starts it): the Virtual Villagers Fun Patcher's own AI filter (an edge-directed 2x step, run twice for 4x when the
  picture is shown at more than twice its size, then a Catmull-Rom fit, redrawing every frame as the game plays) draws the game's 1024x768
  picture at the window's own size, up to 3840x2160, on its own Direct3D 9Ex device. Every picture setting lives on the
  **Upscaling** tab and only there, as on the Virtual Villagers Fun Patcher's (the owner, 2026-12-11): the row is not
  on the Patches tab; its tick is the tab's **AI 4K Filter** switch. **Picture size** is Off or Stretch to Screen (the
  owner, 2026-12-12: "i want two settings mutually exclusive: Stretch to Screen, and off"), kept as `upscaling_fits`
  (`{"vf2": "off" | "stretch"}`) in the local settings file (an older `sharp_picture_fit` is read: `stretch` is Stretch
  to Screen, `bars` is Off), and Off in Default Patches, Select All, Owner's Defaults and Deselect All. The four builds:
  filter off + Off installs nothing; filter off + Stretch to Screen installs the DLL with `Style=pixel-sharp`,
  `Stretch=1` (it needs Fix Vanilla Game Bugs; a patch without it says so and writes nothing); filter on + Off writes
  `Stretch=0` (black bars); filter on + Stretch to Screen writes `Stretch=1` (`Sharp Picture.ini`, the Fish and Plant
  Tycoon Fix Patcher's picture kit's format). (This said the tab keeps an empty place for HD art; that is
  superseded: HD Art shipped.) The Upscaling tab (the owner, 2026-12-08: "I'd like options: Pixel-sharp /
  the 4k filter (rename to AI 4k filter) / the graphics replacement") picks the look: AI 4K Filter (the default)
  or Pixel-Sharp (each game pixel a crisp block, only the seams softened; the Fish and Plant Tycoon Fix Patcher's
  shader), and the AI 4K Filter's **Strength** slider (picture kit v5: 0 to 100 in steps of 5, 50 by default and in
  both presets; `Strength=` in the ini, `--sharp-picture-strength` on the command line): the last pass mixes
  Pixel-Sharp and the filter, so 0 is Pixel-Sharp and 100 the filter alone, exactly as before. Below them a live
  preview (picture kit v7's `filter_preview.py`, a CPU copy of the shader; numpy is used when present, else a smaller
  plain-Python preview) shows the game's Details screen with one family member (the owner, 2026-12-09: "make the pic
  a screenshot of the details screen with a villager on it! for each individual games"), drawn at run time from the
  vanilla game folder by `vf2_picture_preview.py` (no game art ships; the kit's test picture without a folder). Its
  words are the game's own lines (the labels, Done, Female and Yes, each by its string id: `vf2_translations.game_lines`,
  never by its English), drawn in the translation chosen in the Translations window as the game will draw them (UTF-8
  with the game's fonts and the patcher-made glyphs); a line the game would keep in English (not translated, a
  mistake, longer than its space) stays English, and the main window's log names the language and each word left in
  English. Choosing a language in the Translations window redraws the preview in it at once (the window's `on_choice`,
  the main window's `_translation_chosen`). The sample career, likes, name and numbers stay as they are. Over 20 ms of GPU time per frame it steps
  down to 2x for the session. The game is not DPI aware, so above 100% Windows scaling Windows enlarges the finished
  picture. Its own DLL, `vf2sharp_b200.dll` (`runtime\native\build_b200sharp.bat`; no game address: it proves the
  frame's four SDL calls); `vf2fsmouse_b200.dll` asks it where the picture is. Not yet tested in a running game.
- **Scrollable Item Slots (like the Decorate tab)** (an Optional patch, **on by default** and in Owner's Defaults;
  new after B211; needs Fix Vanilla Game Bugs, whose vf2outfits_b200.dll starts it). The owner, 2026-12-04: "Add a
  scrollable items list (the item slots on the left) that acts like the vf2 decorate tab!!! For both vf1 and 2",
  "should have the same amount of slots as the decorate tab. Items are remembered in a dll" and "use dlls and outside
  files unless necessary!!!". The tool tray keeps its nine places (the game's two tools, then seven for items); the
  seven become a window on a list of 512 items, the Decorate tab's storage size (`CFurnitureManager::AddToStorage`
  refuses at 200h). Drag up or down from an empty slot to scroll (the Decorate tab's storage scrolls the same way;
  the stock game has no arrows or wheel there, and its only up/down arrow art, the Align Villagers screen's 141x34
  arrows, does not fit the 73-pixel tray), or turn the mouse wheel over the tray. The store's "tray is full" check
  and its "already in the tray" check see the whole list. The game's save keeps only the nine places in view, exactly
  as stock, so it loads in the unpatched game; the items out of sight are kept in `Patcher\Save <N>\Item Slots.dat` beside the save (checksummed, tied to that save; ignored when the
  places in view no longer match), which Copy, Move, Rename and Delete Player Slot and Back Up Saves carry. Outfits
  keep their pictures while they scroll (Outfit Pictures lends its per-place pictures). Its own DLL,
  `vf2slots_b200.dll` (`runtime\native\build_b200slots.bat`; every game address is proved by
  `runtime\tools\gen_b200_slots_sites.py`, on all 33 B200 matrix variants and both B210 executables). No executable
  byte changes. Not yet seen in a running game.
- **Furniture Layering** (an Optional patch, **on by default** and in Owner's Defaults; new after B212; needs Fix
  Vanilla Game Bugs, whose vf2outfits_b200.dll starts it). The owner, 2026-12-07: "and allow layering of furniture in
  vf2!!! (i want to be able to show things above/below other furniture!!!)" and "both these patches default on in
  owners defaults and defaults". The stock game draws every piece in the order of the key `(priority << 16) + y`
  (`CFurnitureManager::Draw(bool)` gives it to `CSceneManager::AddElement`), so the piece lower on the screen is always
  in front. While a piece is in the hand or selected in the Decorate tab, **Page Up** puts it in front of the next
  piece whose picture it overlaps, **Page Down** behind the next one, **Home** in front of all of them, **End** behind
  all of them and **Insert** back to the game's own order (only while the game's window is in front). Each key adds
  the smallest step to that piece's key that does it; a piece with no step keeps the game's own key exactly. The
  game's own hint line (`CDealerSay`, in the game's font) names the keys when a piece is picked up or selected (never
  over a line of the game's own) and says what each key did; each hint is asked of the Translations DLL by its English
  (`TRA`, like the other companions' game-drawn text), the key names stay as they are. The steps are kept in
  `Patcher\Save <N>\Furniture Layers.dat` beside the save (checksummed, tied to that save; each
  record used only for the piece it describes exactly: its place in the list, item, x, y and orientation); the game's
  backup save (slot + 20) gets the previous file; a missing or damaged file means the game's own order; Copy, Move,
  Rename and Delete Player Slot and Back Up Saves carry it. The save itself is unchanged, so it loads in the unpatched
  game with every piece in its own order. Its own DLL, `vf2layers_b200.dll` (`runtime\native\build_b200layers.bat`;
  every game address is proved by `runtime\tools\gen_b200_layers_sites.py` on all 32 B212 matrix executables). No
  executable byte changes. Not yet seen in a running game.
- **Free Placement** (an Optional patch, **on by default** and in Owner's Defaults; new after B212; needs Fix Vanilla
  Game Bugs, whose vf2outfits_b200.dll starts it). The owner, 2026-12-07: "and free placement of everything!!! (both
  these patches default on in owners defaults and defaults)". The stock `CFurnitureManager::IsLegalSpot` refuses a
  place where the piece's content block meets another object or a cell its rule does not allow, so pieces never
  overlap. The two calls to it (moving the piece in the hand, and the rotate buttons) go to the DLL: the game's own
  yes is kept; a no is allowed when the piece stays usable: not a pet; its y at least 74h and its picture's middle at
  7Eh or lower (the game's own limits; LoadState keeps such a place exactly); every cell of its block on the map and
  not on a wall (material 5); never over an object of the house itself, only over other furniture; never making
  another thing's hotspot unwalkable; and the guard: every walkable region of 16 cells or more stays in one piece
  (no doorway or hallway closed, nobody walled in) and the piece touches a walkable region of at least 256 cells (it
  can be reached). The game's own DropFurniture then keeps the place to the pixel and writes the block, and the
  game's own save keeps it. The unpatched game loads such a save and shows every piece where it was put (overlapping
  blocks are written in the list's order by the game's own LoadState); it just will not let a piece be put down in
  such a place again. Its own DLL, `vf2freeplace_b200.dll` (`runtime\native\build_b200freeplace.bat`; every game
  address is proved by `runtime\tools\gen_b200_freeplace_sites.py` on all 32 B212 matrix executables). No executable
  byte changes. Not yet seen in a running game.
- **Family History log** (`.vf2hist`, an Optional patch, **on by default**, and Enable All and
  `--enable-all` tick it; it was Experimental and off until the 26 October 2026 update of B204;
  new in B204, whose executables carry its loader) - one Family History log per family, in the
  format of the Virtual Families 1 patcher's Family History: one dated record per event, in
  `Patcher\Save N\Logs\History <k>.txt` in the save folder,
  rolling to the next numbered file after 2000 records. Each record is the Virtual Villagers patcher's
  layout: a heading `[YYYY-MM-DD HH:MM:SS] <Kind> <n>` (Conception, Birth, Death, Marriage, Divorce,
  Arrived, Left Home, Generation, New Generation, Renamed, Random Event, Evict Family, Start Over, Family
  Renamed, Family Tree, Daily changes), then `  Label: value` lines and a blank line; each family member is written as
  that patcher writes a villager: the name, then the age, sex, head and body. It records
  marriages and remarriages, same-sex ones included (naming the current spouse and the earlier one, and
  whether that one died or was divorced), spouses lost to divorce (the patcher's Divorce Spouse) or death,
  every conception and birth (twins and triplets marked, with both parents), every death with the game's own
  cause and the person's age, children who join (Adoption Services, The Little Visitor) or leave home
  (college, Boarding School, The Talent Scout), each new generation and its heir, a rename in the Details
  box, a new family, Start Over and Evict Family, and every Random Event as `Email Event: <subject>` or
  `Popup Event: <title>`, the text its dialog shows, with the choice made; and once a game day a `Daily changes`
  record for each family member whose health or sickness changed on its own (the Virtual Villagers Fun
  Patcher's; a time skip is one record). A change of looks (an `Appearance changed` record: Change Appearance, a
  skin tone, gender presentation, Change sex, Reset to original) is written at the family's next save, as the
  Virtual Villagers Fun Patcher writes it, so the log never runs ahead of the save. Rename Family (Tools tab) adds a
  `Family Renamed` record to a slot
  that has a log. Virtual Families 2 has no family surname, so each file is headed with the player name the save holds. An
  existing family's past is filled in once from its Family Tree, marked "backfilled, no date". No other
  file is written: an earlier spouse and why they left (the game erases a childless spouse's Family Tree
  record at death, and Divorce Spouse clears it) are read back from the log's own records. A new family or
  Start Over in a save slot starts that slot's log again (a `Backups` folder in it is kept); Evict Family keeps it. The
  save file is not changed. A companion DLL (`vf2history_b200.dll`) in the Virtual Families 2 Patcher Files
  folder does the work; with the setting off it is not installed and the executable never loads it.
  **Not live tested
  yet** -- see `docs/FAMILY_HISTORY.md` for every hook, its evidence and what is not covered.
- **Last Names** (`.vf2lnam`, an Optional patch, **on by default**, as the Virtual Villagers patcher's Villagers Have
  Last Names; new after B210, **needs the executables rebuilt**; **needs no other patch**) - family members get last
  names as the game makes them: a baby gets the family name the moment it is conceived (its father's by default, or
  by the rules kept with **Last Names...** on the Tools tab: From the mother, 50:50, Random from the names the family
  has ever used, and each person's own rule, which always beats the family's; disagreeing parents' own rules: a coin
  for each child; an own rule stays with the person when a new outfit or hairstyle changes their looks); an adopted
  child (The Little Visitor, Adoption Services) takes the family's last name, as a baby of the current couple would
  (the founder's when that gives none); a married-in spouse and the founder of a family arrive with a random last name
  from a pool of 151 (the owner's list and the Virtual Villagers games' names), one the family has not used while any
  is left. From the father and From the mother never give the other parent's last name; a father the game does not
  know leaves the mother's. A name typed with a last name keeps it; a last name is added only when the whole name fits
  18 bytes; a long name's short form gets none; a revived family member keeps the name they died with. The last
  name is part of the name the game stores. A companion DLL (`vf2lastnames_b200.dll`, loaded right after the Family
  History DLL) retargets eight calls (Impregnate's three AddOffspring calls, the marriage, the new family and the
  three adoptions), each proved on the B200 core and all 32 B210 matrix executables, and draws with its own random
  numbers (never the game's). The visiting **Maid and Gardener** get a random last name too (the owner, 2026-12-07),
  from the same pool and one the family has not used while any is left: drawn the first time each visits, kept in the
  slot's Last Names record so it is the same on every visit and after every save and load, logged once as a `Staff
  last name` record, and shown with their whole name wherever the game names them (the save stays stock; a ninth
  call, the worker's CVillager::Init in SpawnTempWorkersDoing, found by its function's bytes in any executable).
  Emulated with the game's own Family Tree and SpawnTempWorkersDoing code; **not live tested**. See
  `docs/LAST_NAMES.md`; tests: `tests/test_b200_last_names.py`, `tests/test_b200_staff_last_names.py`.
- **Custom Stuff: Your Own Names** (`custom_names`, on by default) and **Custom Stuff...** (Tools tab), as the Virtual
  Villagers Fun Patcher's: the player's own first names and last names join the game's. The window (`src/vf2_custom_stuff_window.py`)
  keeps three lists, `First Names - Male.txt`, `First Names - Female.txt` and `Last Names.txt` (UTF-8, one name a line,
  the Virtual Villagers patcher's format), in the patcher's `Custom Stuff` folder; Check says why a name is refused,
  AI Help writes a prompt and a template, and Save (and every patch) copies the checked names to
  `Virtual Families 2 Patcher Files\Custom Stuff` in the patched copy, read as the game starts. `vf2custom_b200.dll` hooks the one place where the
  game copies a name from its list (`CVillagerBio::SetRandomName`): with the game's list of S names and C of the
  player's for that sex, one of the player's comes with chance C / (S + C). The half of names the game builds from
  syllables is untouched, no name of the game's is replaced, and nothing is written into the executable file or a
  save's layout. Last names join Last Names's list wherever it draws from it. With empty lists nothing is changed.
  Needs Fix Vanilla Game Bugs: `vf2outfits_b200.dll` starts the DLL (`runtime\native\build_b200custom.bat`), which
  holds no game address and finds the naming routine once by its own bytes, or does nothing.
- **Custom Stuff: Your Own Likes and Dislikes** (`custom_likes`, on by default), the same window's Likes and Dislikes
  tab: the player's own likes and dislikes (`Likes and Dislikes.txt`, up to 16 letters each) join the game's. Right
  after the game picks a new person's likes and dislikes, `vf2likes_b200.dll` makes each pick one of the player's C with
  chance C / (S + C), S the game's own list; it uses none of the game's random numbers and changes nobody who is already
  there. A line `racing = running` gives the word the effect of the game's own "running"; a word with no effect is only
  shown. The save only ever holds the game's own numbers: a stand-in with that effect, or one no code of the game asks
  about. Who has which word is kept in
  `<save folder>\Patcher\Save N\Custom Likes.dat`, which follows renames,
  Next Generation and Revive as the looks files do. Logs and other tools that read the save's numbers alone show the
  stand-in. Needs Fix Vanilla Game Bugs: `vf2outfits_b200.dll` starts the DLL (`runtime\native\build_b200likes.bat`),
  which holds no game address and finds its places once by their own bytes, or does nothing. See
  `runtime/native/shared/custom_likes.h`, the same file as the Virtual Families 1 patcher's.
- **Number Duplicate Names Automatically** (`number_names_automatically`, an Optional patch, **off by default**; Owner's
  Defaults and Select All tick it (the owner, 2026-12-17: "Off by default"); the Virtual Villagers patcher's
  "Number villagers who share a name automatically"; **needs Last Names**; DLL only) - a
  baby named like a living family member is numbered the moment it is conceived, right after its last name: it takes
  the next number after the highest one a living namesake holds, an unnumbered one counting as I ("Chip Kenobi" is
  born "Chip Kenobi II"), and never a number given before: every number given, by the DLL or by Repair Saves & Logs'
  Number duplicate names, is kept in `Patcher\Save N\Number Names.dat` (the Virtual Villagers patcher's file, header `VF2 NUMBER NAMES v1`, with the save's own
  `auto<TAB>on/off` line). A name that already ends in a numeral, or a numbered name longer than 18 bytes, is left for
  Repair. Each save's own setting is Repair Saves & Logs' **Number family members who share a name automatically** tick
  (the file's `auto` line, the Virtual Villagers patcher's tick and its hold of the Number duplicate names row): off,
  that save's babies are not numbered. `vf2numbers_b200.dll` (`runtime\native\build_b200numbers.bat`) holds no game address and installs no hook:
  `vf2lastnames_b200.dll` loads it while `vf2numbers.ini` says `NumberNamesAutomatically=1` and asks it for each
  baby's number in its Impregnate handlers, reading the others at home from the household array the baby is in (no
  new pin, no executable byte). A new family sets the earlier family's file aside, as the Last Names record. **Not
  live tested.** See `docs/NUMBER_NAMES.md`; tests: `tests/test_b200_number_names.py`,
  `tests/test_number_and_cut_names.py`.

- **Family Statistics** (`family_statistics`, an Optional patch, **on by default**, **requires the Family History
  log**; new after B210, **DLL only: no executable byte, no matrix rebuild for it**) - the Virtual Villagers patcher's
  Village Statistics for a family game: at every save of a family slot, a plain text file beside the save,
  `Patcher\Save N\Statistics.txt`. Now: the family members at home, the oldest
  of them, the current generation. Counted from the family's own Family History log: generations begun, babies
  conceived, babies born (single births, twins, triplets), marriages (remarriages, same-sex marriages), divorces, who
  joined and how, who left home and why, deaths by cause, the oldest age at death, family members renamed, Random
  Events (Email Events, Popup Events). Every row counts exactly what it says; what Virtual Families 2 does not record
  (money earned or spent, careers reached) is left out rather than guessed. The statistics belong to the living
  family, not to the slot: a new family in the slot (nobody shared with the family recorded at the last save, or the
  record unreadable) starts new statistics and the old files are moved aside, never deleted; a file open in another
  program is never replaced; the state file is versioned. `vf2stats_b200.dll` holds no game address:
  `vf2history_b200.dll` loads it (switch `vf2stats.ini`) and chains theGameState's Save slot 14 for it, proved by a
  new pin (`gs_save`) in `runtime/b200_history_sites.py`. **Not live tested** -- see `docs/FAMILY_STATISTICS.md`.

- **Random Events Scale With Money** (`events_scale_with_money`, an Optional patch, **off by default and in Owner's
  Defaults**, ticked by Select All, **requires the Family History log**; new after B213, **DLL only: no executable
  byte**) - the owner's Q55 ("Scale by money only", 2026-12-15), the Virtual Families 1 patcher's row and the Virtual
  Villagers patcher's Island Events Scale With Stored Food and Tech Points with the family's money: a Random Event's
  money gain or loss becomes the game's own amount plus a tenth of the family's money (whole dollars, rounded down;
  none at $0 or less), never less than the game's own, sign kept, within a 32-bit int. 30 of the game's events (those
  whose words show the amount, and The Broken Window's hidden roll); a price the words name before the choice and the
  career pay of Professional Network, Professional Association Award and Professional Career Training stay the
  game's. More Events are scaled the same way (vf2customevents_b200.dll asks the DLL), except The Family Trip's price
  and an amount their words fix: a price a button names (The Ice Cream Truck's $15, Fix-It Afternoon's $20 call, The
  Lost Tooth's dollar) or a small amount the words name (Lost Tooth's coin under the pillow, Lost Cat Found's small
  thank-you, the Yard Sale's loose change, the library's forgiven late fee, The Big Game's ice cream after a loss);
  Custom Events are not. `vf2moneyevents_b200.dll` holds no game address: `vf2history_b200.dll` loads it
  (switch `vf2moneyevents.ini`) after its own pins are proved, and it retargets three calls (the event dialog's two
  compose calls and The Broken Window's money call). Its pins (`runtime/b200_money_events_sites.py`) are
  proven on the B200 and B209 core executables (and the B213 core): each found exactly once, every derivation agreeing.
  **Not live tested.**

- **Original Looks** (`original_looks`, an Optional patch, **on by default**, **needs Fix Vanilla Game Bugs** and, since
  the owner's answer of 2026-12-13, no Cheat Upgrades; DLL only) -
  keeps each family member's first-seen sex, head and body in `...\Data\Original Looks\Original Looks - Save N.dat`
  (a look the game itself gives is folded in; the patcher's own changes are not) for "Reset to original" in Change
  Appearance (Details Screen Upgrades) and, with Cheat Upgrades, on the Story / Cheat Upgrades page: the original head
  and body, gender presentation off and the sex back through Change sex, then
  Skin Tones' `B200Skin_ToneReset` when it has it; one "Appearance changed" record (How: Reset to original).
  `vf2origlook_b200.dll`, started by `vf2outfits_b200.dll` (Fix Vanilla Game Bugs) and loaded by `vf2story_b200.dll`
  too while Cheat Upgrades is on (switch `vf2origlook.ini`). **Not live tested.**

**Asset and UI mods**

- **Virtual Families 3 Furniture** - VF3 furniture imports, including the plaid/striped/flowered living-room set.
- **Add Custom Couches and LDW Posters** - custom couch colourways and the LDW poster set.
- **Add Invisible Furniture - Visible Graphics** and **Swap Invisible Furniture Graphics with Transparent Graphics** - the invisible furniture set, with a companion setting that swaps in fully transparent art. Nine outdoor pieces: the Kiddie Pool, Full-Size Pool, Hammock, Picnic Table, Patio Table, Yoga Equipment, Lounger, Spa Lounger, and (B193) Ping-Pong Table. Each borrows its donor's placement map byte for byte, so villagers treat it as they treat the piece it was cut from. Before B180 that was true only of the donors the base game ships: a borrower whose donor is one of the 34 maps Mobile Furniture Behaviors implements silently received the raw mobile map instead of the desktop-safe one, which is why villagers used the invisible Spa Lounger and Lounger wrongly. B180 routed those borrowers to the donor's desktop-safe map, which fixed the peep-slot anchors but also left them with almost no collision geometry: that map is deliberately sparse, which is correct under the donor's own name and not usable as a borrower's only map. The Patio Table borrower fell from 241 occupied cells to 8, the Picnic Table from 237 to 8, and both loungers from 154 to 12. A borrower now keeps the donor's geometry and takes only the translated anchors, so it has both. The donor's own map is unchanged. See `docs/discoveries.md` for the measurements.
- **Four new visible furniture items** - Exercise Bike, Home Gym System, Ping-Pong Table, and Spa Lounger. These are ordinary store items with their own art, each built on the same donor arrangement as the invisible pieces above. Until B180 this patcher gave none of them a drop route of its own: its drop dispatcher matches on item id, and only the Invisible Spa Lounger was ever listed. (Corrected 2026-12-29: this used to say that none of them did anything on a drop and that their placement maps were never consulted. The game's own hotspot path runs first and does read those maps; only the Home Gym System was reported as doing nothing.) B180 gives the **Spa Lounger** a route of its own. The **Exercise Bike**, **Home Gym System**, **Ping-Pong Table** and the Yoga Equipment now each have villager actions of their own as well, described under "Actions for the added furniture" below. That replaces an earlier arrangement in which three of them borrowed a base-game action and relabelled it, and the Home Gym System had no action at all -- it was reported in play as doing nothing, which was accurate, because the Yoga Equipment it was modelled on consults no furniture in the base game. Those are actions a villager chooses on their own. **All of these drop routes are now confirmed in play by the owner** -- see the end of this entry. Which of them has a drop route of its own depends on **Behavior Patches** -- the behavior-only executable overlay, not **Add mobile furniture behaviors**, which is a separate setting with its own `.vf2beh` runtime flag. With Behavior Patches off, only the Spa Lounger does, and the others rely on the game's native hotspot path, which dispatches on a hotspot rather than on an item id and so cannot tell one added item from another. With it on -- it is on by default -- the Exercise Bike, Home Gym System, Yoga Equipment and Ping-Pong Table are each matched by exact item id before the stock hotspot is consulted, so a drop on one reaches that item's own action. That routing is present in the emitted source. The owner has confirmed in play that dropping a villager on the Spa Lounger, Patio Table, Picnic Table, Exercise Bike, Home Gym System, Ping-Pong Table, Lounger and Yoga Equipment -- visible and invisible alike -- reaches those items' own actions (B195 fixed the case where transparent art stopped the drop resolving at all). **No added-furniture drop route is outstanding.**
- **Invisible Workspace Upgrades** - invisible variants of the workspace upgrade props.
- **Invisible furniture counts as the real thing** (B199, every patched executable). A few places in the base game check for one exact store item rather than for a kind of furniture, so the invisible copy of that item did not count. They now accept the invisible copy too:
  - **Goals:** "Staying cool in the pool" completes when you place an Invisible Kiddie Pool or Invisible Full-Size Pool, and "Let's dance" when you place an Invisible MP3 Player. Both are confirmed in play (a village whose only pool or music player was the invisible one).
  - **Kiddie pool play:** children splash and play in an Invisible Kiddie Pool on their own, as they do in the stock one (the two activities required the stock pool by item number).
  - **Happiness:** villagers who like music, swimming or resting get the same happiness bonus from the Invisible MP3 Player, the invisible pools and the Invisible Hammock as from the stock pieces.
  - **Clicking the Invisible MP3 Player** plays its music even when no stock MP3 player is placed.

  Everything else already treated the invisible pieces like their stock versions: the furniture a villager chooses on their own is recognised by the kind of object it is, which the invisible copies share, and every route this patcher adds lists both. A sweep of the base game for every invisible item's stock id (2026-10-01) found only the places above.
- **Lorsieab2's Custom Map Images** - replacement map art.
- **Transparent Menu Bar** (on) and **Transparent Decor Tab** (on) - UI chrome transparency. A third transparency setting, **Transparent Store Bar**, is defined but is not in the bundle; see [What's included](#whats-included). (**Store Scroll Bar** is a separate thing entirely -- it *adds* a scroll bar to the store rather than making anything transparent, and is listed under the experimental rule changes above.)
- **White Birds** - recoloured birds.
- **Glowing Collectibles** - makes collectibles easier to spot.
- **Misc Graphics Fixes** - assorted art corrections.
- **Add loose optional visual mod graphics** - drops the loose optional visual mods into the modded folder.
- **Add optional song mods** - optional music replacements.
- **No AI Icons** - requires Cheat Upgrades; swaps the late Special Upgrade icons for non-AI artwork.

**Most of the release bundle is on by default.** Of B222's 88
settings (the 86 of B221, B220, B219 and B218 plus **Fraternal Twins/Triplets** and **Louder Pet Sounds**), 56 arrive enabled when you pick **Default Patches**; the 32 off are **Fraternal Twins/Triplets** (on in Owner's Defaults) and the seven B210 had off (the four
cheats above, **Swap Invisible Furniture Graphics with Transparent Graphics**, **Use Unicode Font (overrides
in-game fonts)** (the other way to show Unicode; **Render Unicode with In-Game Fonts** is on), and **Up to 28
Children**, which is Experimental and which **Select All Patches** leaves off too), the eleven **Difficulty
Sliders** (off for players: at 1x and 10% they are the normal game), **Learning Skills Never Fails**, **Skin
Tones**, **Sharp Full Screen Picture (AI 4K Filter)**, **Content Filters**, **Content Notes**, **More Events**,
**Every Random Event Can Happen**, **Change Sex and Gender Presentation**, **All Children Collect Together**
(on in Owner's Defaults), from B212's in-place update, **Revive**, as the Virtual Villagers patcher's Revive
(the owner, 2026-12-08; B212's first build had 51 of 78 on and 27 off), and, from B213's in-place update,
**Number Duplicate Names Automatically** (on in Owner's Defaults and Select All; the owner, 2026-12-17: "Off by
default"), **Family Event Packs** (on in Owner's Defaults, as the Virtual Villagers patcher's event collection)
and **Random Events Scale With Money** (off in Owner's Defaults too). The new rows **Full Names on the
Details Screen**, **Scrollable Item Slots (like the Decorate tab)**, **Add the Red Ball**, **Original Looks**,
**Furniture Layering** and **Free Placement** are on (B213's first upload and B212: 53 of 81 on; B211: 47 of 71 on; B210: 42 of 49 on; B208 and B209: 41 of 48; B207: 40 of 47; B206: 37 of 43
on; B205: 39 of 41 on). The `(on)` marks below are therefore not an exhaustive index --
they were added to entries where the default has surprised people, and an
entry without one is not thereby off. The shipped `manifest.json` is the
authority, and the GUI shows each setting's real initial state. Unticking a
content setting removes its art, placement maps and sounds, but **not** its
store rows: the furniture, outfit and hairstyle rows are compiled into every
patched executable, so they stay listed. Base-game autonomous behavior choices
and likelihoods are left alone except where a patch documents otherwise --
and Behavior Patches does change several stock likelihoods; see
[Behavior Patches in detail](#behavior-patches-in-detail).
**Corrected 2026-09-29:** this paragraph used to say "Every optional feature
is absent when its setting is off", which is untrue of the store rows. As of the audit date above the owner has confirmed
in play: every added-furniture drop route, the Home Gym's caption variation,
the Cheat Upgrades (including Same-Sex Marriage, now Marriage Candidates, and Reroll of Marriage
Candidates) and the room renovations. The **Picnic Table meal prop** and B196's
**raised ping-pong frequency** are confirmed in play as well, so of the
features this audit examined nothing is left awaiting in-game confirmation. `docs/REQUEST_LEDGER.md`
records the per-request status and `docs/Transparency Log.txt` records the
disclosures.

### Known issues

None open at the moment.

- **Fixed in B197: a crash when dropping a villager on the Invisible Patio
  Table** (issue #378; also the Invisible Picnic Table, Invisible Lounger and
  both Spa Loungers), once the store's **Pets** page had been shown. Their
  placement maps carried mobile hotspot numbers the PC game's drop handler has
  no entry for. It was reproduced on B196 and no longer happens on B197; see
  `docs/B197-release-notes.md`. **Superseded, recorded as wrong:** this entry
  used to say the crash had not been reproduced, that no fix had shipped, that
  a reproduction was the missing piece, and that bad weather with the drinks
  already drawn was the trigger.

## Cheat Upgrades in detail

Enabling **Cheat Upgrades** adds 43 rows under Special Upgrades. **All 43 are
free.** **The owner confirms the Special Upgrade rows work in play
(2026-09-24).** **Corrected 2026-09-29:** this used to say Enable Same-Sex
Marriage and Allow Reroll of Marriage Candidates cost 10,000 coins each. Both
have been free since PR #95 ("Make every Cheat Upgrade free"); the build sets
their catalog price to 0 and a test pins it.

The toggle rows and the armed pregnancy one-shots are cancelled by buying them
again: an armed one-shot shows a checkmark, and arming one clears the rows it is
mutually exclusive with. **Divorce Spouse is not one of them.** It takes effect
the moment you buy it and saves immediately, so there is nothing to cancel and
buying it again will not bring the spouse back.

**Money**

| Row | Effect |
| --- | --- |
| No Money | Sets coins to 0. |
| Add 100 coins | Adds 100 coins. |
| Add 10 thousand coins | Adds 10,000 coins. |
| Add max amount of coins | Sets coins to the game's maximum. |

**Food**

| Row | Effect |
| --- | --- |
| No Food | Sets food to 0. |
| Add 100 food | Adds 100 food. |
| Add 10 thousand food | Adds 10,000 food. |
| Add max amount of food | Sets food to the game's maximum signed amount. |

**Store**

| Row | Effect |
| --- | --- |
| Unlock everything in the store | Unlocks every generation-locked store entry across all categories. Buy again to restore the original locks. |
| 2x Prices | Everything in the store costs twice as much. |
| 5x Prices | Everything in the store costs five times as much. |
| 100x Prices | Everything in the store costs an insane amount. |
| Reset Price Multiplier | Restores original calculated prices. |

Price modes affect every purchase routed through the store price calculator.

**Achievements, puzzles, and collections**

| Row | Effect |
| --- | --- |
| Reset Achievements | Resets all goals and progress. |
| Complete all Achievements | Completes every currently enabled achievement and awards its normal coin reward. |
| Reset Ants | Resets the ants puzzle so it can be completed again. |
| Reset all collections | Removes every collected item and resets collection progress. |
| Complete all collections | Completes every collection and its related achievements. |

**House and yard**

| Row | Effect |
| --- | --- |
| Trigger all house malfunctions | Causes all possible malfunctions, including sink/toilet leaks and oven/dryer fires. Useful for the "Handyman" goal. Makes the Router offline. |
| Fix all house malfunctions | Fixes every active malfunction and brings the Router back online; clears all 11 malfunction props without resetting ants. |
| Fill available house slots with trash | Spawns 15 pieces of house mess: 5 dirt smudges, 5 socks and 5 wrappers through the native spawners, cycling every sub-type (the cycle carries over between presses, so all six sock sub-types are reached); stops early when the 30 mess slots are full. Will not work if the Maid is active. |
| Clean House | Removes the same four indoor mess categories as the stock Housekeeping Services event. Yard weeds and the laundry-room sock pile are preserved. |
| Fill available yard slots with weeds | Spawns 15 weeds cycling all four weed types through the native spawner (4/4/4/3 per press; the cycle carries over between presses, so the type that gets three rotates); stops early when the 30 mess slots are full. Will not work if the Gardener is active. |
| Clean Garden | Removes every weed from the yard without affecting other collectables. |
| Max out sock pile | Sets only the laundry-room sock pile to 1,000,000 socks. (Earlier builds set 2,147,483,647, which could break the three sock-laundering goals. Every executable now repairs such a save when it loads: negative laundering-goal progress becomes 0 and an oversized or negative pile becomes 1,000,000. Healthy saves are not changed.) |
| No sock pile | Clears the laundry-room sock pile without awarding sock-laundering progress. |

The Dryer lint fire remains a legitimate native random malfunction and requires a Dryer.

**Marriage and family**

| Row | Effect |
| --- | --- |
| Force Marriage Email | Queues a normal base-game marriage proposal with native candidate rules. |
| Marriage Candidates | Opposite sex (the default), Same sex or Either. Each purchase moves on to the next choice (Opposite sex, then Same sex, then Either, then Opposite sex again), saves the game, shows a message naming the choice and writes a Cheat record ("Marriage candidates: Opposite sex -> Same sex"). With Either, each new candidate is the same sex as the family member or the opposite sex, 50% each, rolled again for every candidate (so again on Reject with Allow Reroll). A same-sex couple from Either has the same private romantic time as any same-sex couple. Each save keeps its own choice. It replaced the Enable Same-Sex Marriage toggle: a save where that was on reads as Same sex. `vf2story_b200.dll` does it (no new executable was needed: `runtime/b200_story_sites.py`); without that DLL the row is the old toggle and Either is read as Same sex. A game whose code it does not know is left as it is, and `vf2story.log` beside the DLL says so. The feature is built into every patched executable; this row (and so Cheat Upgrades) is what turns it on. |
| Allow Reroll of Marriage Candidates | Toggle. Lets Reject generate a new candidate until Accept is clicked. |
| Divorce Spouse | One-shot action. **WARNING: permanently removes the spouse from the Family Tree and House.** |

**Pregnancy one-shots**

| Row | Effect |
| --- | --- |
| Force Successful Pregnancy | Makes the next eligible try-for-baby attempt pass its pregnancy roll. Stays armed until the native birth routine succeeds. |
| Next Babies Male | Makes every baby in the next successful birth male. Replaces the Female one-shot. |
| Next Babies Female | Makes every baby in the next successful birth female. Replaces the Male one-shot. |
| Next Pregnancy Singleton | Makes the next successful birth one baby. Replaces Twins/Triplets. |
| Next Pregnancy Twins | Twins when two child slots are available, otherwise safely uses available capacity. |
| Next Pregnancy Triplets | Triplets when three child slots are available, otherwise safely uses available capacity. |

**Wellbeing** (each applies to everyone currently in the house)

| Row | Effect |
| --- | --- |
| Clear All Illnesses | Cures every symptom and infection, clearing the same illness fields the game clears itself. Changes no other part of a villager: food groups are kept (before the 27 October 2026 B204 update it also cleared them). |
| Max out Happiness Bar | Fills the Happiness bar. |
| Max out Energy Bar | Fills the Energy bar. |
| Max out Fed Bar | Fills the Fed bar, so nobody is hungry. |
| Max out Health Bar | Fills the Health bar. Does not revive anyone who has already died. |

**Story / Cheat Upgrades** (the Virtual Families 1 patcher's page, after B211; **needs the executable rebuilt**,
**not live tested**)

The free row **Story / Cheat Upgrades** (item 0x15F, the Health Plan's icon) opens a window of the companion DLL
`vf2story_b200.dll`, which an executable with Cheat Upgrades built loads (the patcher installs it in the Virtual
Families 2 Patcher Files folder only while Cheat Upgrades is ticked; the row is listed only while it runs). The DLL
holds no game address: the executable hands it `VF2StoryHost`.

| Part | Effect |
| --- | --- |
| Story buttons | Revive a Family Member, Pick an Event and Custom Events: each buys that row exactly as the store does (its own price, $0 with Free and Guaranteed Cheats, the price cheats and the Prices slider applied, paid through the store's money call; then the row's own purchase, which gives the money back when nothing happens). Greyed out while the row's setting is off. |
| Set exact values | One family member at home: age 0 to 100,000,000 years, health 0-100 (0 is how the game marks a death, so it asks Yes / No first: the family member may die, or the game may behave unpredictably), happiness and energy 0-100 (the game's own setters keep them at 1 or more, so 0 asks OK / Cancel first and is written into the field directly; the game raises it again at its next change, and nothing the game does divides by them), Fed 0-99 (hunger 1-100). A blank box keeps the value. |
| Owned Upgrades... | A tick box for every one-time upgrade the family can own: the 10 Home Renovations, the Anti-spam Software, the Rockhound Certificate, the On Call Maid and Gardening Services, the Brokerage Account, Food Club, Health Plan and Lucky Rock (ticked = owned, read when the window opens). Apply asks first (Yes / No, No the default), listing every change and that the Brokerage Account's rate drops to 1% when it is turned off, then makes each change the store's own way through the executable (`VF2StorySetOwned`: a Special Upgrade's own purchase; the store's buy-again removal; given as the game opens an owned one when the save loads, so no builders come) and saves. Turning one on is free. Not listed: the career upgrades (the game has no way to remove one), the mobile renovation styles and Bathroom 2 remodels (a look, not something owned), services and consumables. Needs host version 2 (an older executable greys the button out). |
| Add children (age 2-13) | The Virtual Families 1 patcher's area, words and refusals: Name (optional), Age 2-13 (5 to start) and four buttons. **Spawn child in house (male / female)**: the couple's own child, made as a birth makes one (the game's twelve-argument `SpawnSpecificPeep` with the parents' names, heads and bodies; one parent in the house stands for both), its skin tone by Skin Tones' baby rule from the parents and its last name by the parents' rule (Family Members Have Last Names). **Spawn outside child in house (male / female)**: an adopted child from outside, as the Little Visitor event's "Adopt" choice makes one (the game's random look and tone, the family's last name, the two achievements' progress). Either way the child goes straight into the Family Tree (Up to 28 Children counts), free, with no event, e-mail or popup, and the Family History log writes an "Arrived" record ("How: Spawn Child" with the parents, or "How: Adopted (Adopt Outside Child)"). Refused, in Virtual Families 1's words: no family yet, no room for another child (six, or 28 with Up to 28 Children), an age outside 2-13, no parent in the house (the couple's child only), the house is full; each refusal is also logged, as a "Purchase refused" record with the button, the age typed and the refusal. A name longer than the game's 24 bytes keeps a short form and the whole name (Render Unicode), else it is cut. `vf2story_b200.dll` does it with the game's own calls (`runtime/native/b200story/story_game.inc`; no new executable was needed); in a game whose code it does not know the area is grayed out and `vf2story.log` says so. |
| Risks | A grown-up (18 or older, or with a career or a baby on the way) made a child, a child made older than 18 (the game's step at 19, leaving for college with no career, may be skipped), an age past 70 (the game's own old age), past 150 with Older Villager Mortality Curve, or past 3,276 (the Oldest Villager record's limit) asks "Recommended to make a backup of the save. May cause issues with gameplay. Continue at your own risk!" first (OK / Cancel, Cancel the default). |

**Stock Flea Market ownership toggles**

| Row | Effect |
| --- | --- |
| Anti-Spam Software Ownership | Installs or uninstalls the Anti-spam Software without using a computer. Buy again to switch it back. |
| Rockhound Certificate Ownership | Grants or removes the Rockhound Certificate, which lets the family dig for fossils. Buy again to switch it back. |

### Which store rows show a checkmark

The store draws a checkmark on any row it has nothing left to sell. For rows
whose "active" is a state you can be in and come out of, purchase history is
the wrong question, so those rows are answered from live game state instead:

- The four Special Upgrades, each checked against the state it actually sets --
  Brokerage Account against the banking interest rate, Food Club and Lucky Rock
  against their own flags, and Health Plan against the saved entitlement.
- Unlock Everything In The Store, checked by asking whether every lock is in
  fact open.
- The three price multipliers and Reset Price Multiplier. These are mutually
  exclusive, so at most one multiplier ticks, and Reset ticks when none is in
  force.
- Marriage Candidates (checked while it is Same sex or Either) and Allow Reroll
  Of Marriage Candidates (a plain toggle).
- Force Successful Pregnancy, Next Babies Male/Female, and Next Pregnancy
  Singleton/Twins/Triplets, read from the armed-cheat mask.
- Anti-Spam Software and Rockhound Certificate ownership, read from the game's
  own ownership state rather than from the purchase.
- Every house renovation -- the ten native rows, and both added renovation
  catalogues, each of which carries its own active byte.

Only the drawing is affected. The click path still reads the real answer, so a
reversible row stays clickable: buying Unlock Everything a second time restores
the locks, and buying a different multiplier still switches to it.

Unlock Everything In The Store is saved with the village and re-applied when
the save is loaded; it used to reset silently on every relaunch. Cheat state
saved with a village -- the store unlock, the armed pregnancy rows, and the
Marriage Candidates choice and the Reroll toggle -- is acted on only by an executable built
with Cheat Upgrades. An executable without them keeps the base-game store locks,
pregnancies, marriage candidates and Reject button, and the saved state comes
back when you return to a Cheat Upgrades executable. A same-sex marriage that
already exists keeps working in every executable.

The two Flea Market rows themselves are untouched base game, and both are independently repurchaseable in every patched executable — including saves where the effect flag is already cleared. Elsewhere, rebuying the Maid or Gardener fires that worker, and rebuying an owned house renovation returns it and rebuilds the native content map so it can be purchased again.

## Current furniture-routing status

The current source routes the Exercise Bike, Home Gym System, Yoga Equipment,
and Ping-Pong Table by exact item id on manual drop. Their own behavior
handlers reuse donor animations and durations, but donor `PlanToGo` calls are
hooked so the selected placed-item destination survives. No ownership check
gates the donor behavior; with no matching placement, the native donor action
falls through unchanged. The current main playtest was regenerated from
current `main` with behavior
patches enabled, and its complete package passed a 15-second startup smoke
test. The owner has since confirmed every one of these drop routes in play
(see **Four new visible furniture items** above). **Corrected 2026-09-29:**
this paragraph previously ended "In-game/player QA is still separate and not
complete", which those play confirmations superseded.

## Spa treatments

Dropping an adult on a **Spa Lounger** or an **Invisible Spa Lounger** starts a
treatment. One villager receives and another gives, and the two halves are
deliberately not symmetrical: receiving can also start on its own through the
autonomous table, while giving is manual-drop only. Giving needs a second
villager already receiving on that same lounger, and autonomous selection picks
one villager at a time, so an autonomous giver would mime a massage at an empty
chair. That asymmetry is intended, not a gap.

The route is locked to those two items by item id, in two independent places -
the drop dispatcher and the slot finder. Both matter. Every lounger in the game,
stock and mobile alike, answers to the same `eObjectChaise` object, so gating on
the object alone would send a villager to whichever chaise happened to be
nearest and have them mime a treatment on it. The slot finder walks the placed
furniture array and resolves an actual free Spa Lounger before anything is
committed.

The giving villager works for `GetRandom(11) + 55` ticks, about one real
minute. The receiving villager settles against that same tick budget and then
holds the sleep strip for `GetRandom(180) + 180` animation frames — the
hammock's own rest length — because `PlanToPlayAnim` counts frames, not ticks,
and sizing the strip from the leftover ticks is what used to make the receiver
get up while the giver was still working (fixed in B191). The receiver's rest
starts when they lie down and is not re-planned when a giver is dropped on
them later, so a giver added in the last moments of a rest can outlast it.
The receiving villager takes the nap's own posture, chosen from the placed
lounger's orientation rather than assumed, so a lounger set the other way round
does not have someone lying across its arm. When the rest ends the receiver
plays `gulpahh_01.ogg` once, gains 2 dirtiness and **recovers** 7-11 energy; the
giver's plan is the work interval alone, with no sound, dirtiness or energy
change. **Corrected 2026-09-29:** this used to say "both halves pay dirtiness
and energy" and that the sound "plays periodically through the treatment";
neither matches the code, which plays it once, after the rest.

One honesty note on the duration: it was written to the nap's pattern, and the
byte-level provenance was not re-confirmed against a native `TakingANap` symbol,
which does not appear under that name in the checked-in disassembly. Treat it as
matching the nap's form rather than as read out of the native routine.

## Behavior Patches in detail

**Behavior Patches** mainly does two things: it adds behaviors to the villager
AI's autonomous candidate table, and it varies the visible action text of
behaviors that already exist. For those two, the candidate keeps its native
object search, walking, animation, sound, and failure handling, and only
selection eligibility and the displayed label change.

Three parts of the patch go further than that, and are described in
**Substantive changes** below: the hammock rest builds its own plan sequence,
six-child private romantic time changes an outcome, and the computer drop gains
a choice it did not have.

**Stock likelihoods this patch changes**

Several candidates in the lists below are ones the base game **already** lets
villagers choose on their own. For those, Behavior Patches does not only keep
them selectable: it replaces the base game's weight with its own fixed value,
which also removes the base game's per-villager +/-20% variation. Decoded from
the base game's `InitAI` and the B196 Behavior Patches executable (**recorded
2026-09-29; whether these cuts are wanted is the owner's decision**):

| Candidate | Base game | With Behavior Patches |
| --- | --- | --- |
| Heat up food (`0xD5`), Look for snacks (`0x25`) | 10000 | 450 |
| Get a drink (`0x19`) | 4000 | 450 |
| Watch TV (`0x3E`) | 4000 | 650 |
| Browse the web (`0x5A`) | 3300, from age 14 | 650, all ages |
| Nap on the couch (`0x83`) | 3000 | 350 |
| Work out (`0x4A`) | 3000 | 450 |
| Grande latte (`0xD9`) | 2000 | 150 |

The same fixed values are written again every time a family is loaded, so a
weight changed by praising or scolding a villager does not survive a reload.
Earlier text in this section said the candidates keep everything native and
"only selection eligibility and the displayed label change"; for the weights
above that was not the whole story.

**Made autonomously selectable**

- Hammock anchored rest (daytime, in normal weather or Sunny -- the sun-beam weather Bottled Tropical Sunshine produces -- only, never in Foggy, Raining, Stormy or Snowing weather; and -- the base game's own rule, kept deliberately -- only when the villager is tired: energy 65 or lower; a manual drop has no such limit; **corrected 2026-09-30:** this entry used to name only the weather limit and left out the daytime and energy limits, so a rested villager ignoring the hammock looked like a bug), warming hands by and watching the fireplace, pinball / slots / pachinko / pool table / foosball, and random radio or MP3 dancing/listening — all ages.
- Playhouse and playground (daytime only), playing quietly at the kids table, drawing at the easel, the sandbox, the toy train table, and "driving like a grownup" — children only.
- Mending a button and ironing clothes — from displayed age 14.
- Kitchen, office, and workshop career work are *not* on this list: the stock game already chooses them on its own, and Behavior Patches leaves their selection weights, praise training and age/career gates exactly as vanilla, so career progress works as in the unpatched game. Only their captions vary. (Up to B196 the patch reset these weights at every load, which erased the praise that drives career progress.)
- Checking weight, playing video games, browsing the web, watching TV, getting a drink, heating up food, looking for snacks, preparing a meal, bookshelf reading, showers and baths (including the north shower), coffee/tea and the rare grande latte, cocktails, the trampoline, board games, the swimming pool, watering flowers/roses/window boxes, bathroom sink washing and grooming, the telescope, working out, breakfast, teen homework, and teen online exams.
- **Working out, the Home Gym System and the Yoga Equipment in normal weather and Sunny** (the sun-beam weather Bottled Tropical Sunshine produces), never in Foggy, Raining, Stormy or Snowing weather. The base game allowed working out (and the quick workout) in normal weather only, and the Home Gym and Yoga actions, which are built on those two, inherited that rule. A manual drop has no weather limit.
- Teaching first words and the infant-care label family — nursing mothers carrying a baby only.
- **"Needs to sit down" on couches and chairs** (`CBehavior::UseCouch`, `0x189`). This is the behavior a manual drop on a couch or chair runs via `CHotSpot::Couch`, and it is enabled as its own autonomous candidate at weight 450 so the AI picks it too. The stock game has no autonomous record for it, so there is no candidate age gate; the couch requirement lives inside the behavior (it links to a free couch or chair, or does nothing). **Corrected 2026-09-29:** previously "Native couch and age gates are retained".
- **RestingBody** (`0x127`) and its resting label family. Autonomous for all ages at weight 450. Its native sittable targeting and plans are retained. When **Add mobile furniture behaviors** is also enabled, that patch runs last and raises this candidate to weight 2000, where it additionally carries the chaise sunbathing and sit-down routes.

**Label variations**

Grouped visible-label variants are applied to the native TV, web, video game, radio, reading, petting, mending, ironing, telescope, workout, career, shower/bath, coffee/tea, cocktail, pool, sandbox, toy train, playground, and snow-play routes. The wrappers preserve the original behavior plans and only change the displayed action text.

The sit-down pool is shared: the couch/chair route, the chaise route, and RestingBody's own resting labels (`Resting`, `Resting legs`, `Resting tired feet`) all draw from the same age/career/gender-aware label set. RestingBody's wrapper only substitutes a label when the native behavior actually emitted one of its three stock resting labels, so no other native label is disturbed.

**Actions for the added furniture**

Each added item has villager actions of its own rather than a variation of the
base-game item it was modelled on. The distinction matters in play: a villager
using the Exercise Bike is performing a bike action, not a treadmill action
relabelled at the last moment.

- The **Exercise Bike** has its own walking and running actions, labelled
  **Using the exercise bike** and **Doing high-intensity cycling**.
- The **Home Gym System** has its own workout action, with ten variations:
  lifting weights, doing crunches, cardio exercises, resistance training,
  strength training, aerobic exercises, endurance exercises, stretching,
  high-intensity interval training, and weightlifting.
  - **In builds before B185 a villager only ever showed one of the ten, and
    B185 contains the intended fix for that.** Whether the defect actually
    ends there was an open question for several builds, and it is now
    answered: the owner has confirmed in play that the captions do vary. What
    was observed before the fix: all ten were built and emitted, but the
    selection was stuck, so
    whichever variation a villager rolled on their first visit was the one
    they showed for the rest of the game. Reported in play as the gym "only
    showing one action out of its full possibilities", and that report was
    accurate.
  - The cause was not the label cache, which expires correctly. The villager's
    behaviour label persists in memory after a behaviour ENDS, and the code
    that decides "is this villager already doing X" read that leftover text --
    so every later session matched it and re-used the old label instead of
    rolling again. The same defect applied to every multi-label group -- 41 of the 59 groups carry more than one label -- not only the
    gym; it was simply most visible there because the gym has ten.
  - Fixed by asking the label cache, which is keyed to the specific behaviour
    instance, whether the label still belongs to the activity actually running.
    The intended effect is that a villager who is mid-workout keeps their
    caption rather than flickering, and that a new session rolls again. That
    is what the code does.
  - **Confirmed in play.** The owner has since watched a villager use the gym
    across sessions and reports that the captions **do** vary. That is the
    in-game observation this entry spent several builds waiting for, and it
    settles the question: the fix works in the shipped game, not merely in the
    emitted source.
  - **What the static evidence could and could not show, kept for method.**
    Before that observation the entry rested only on build evidence, and it is
    worth recording why that was never enough. The fix is present in the
    emitted C++: the gym's ten string ids are in the generated source, and the
    generator the B185 build ran is byte-identical to the one on main. All 32
    B185 executables differ from the B184 build they were seeded from, which
    rules out a seeded build inheriting the previous release's binary
    untouched -- but a full relink changes every hash whether or not any
    particular feature is in it, so that showed the executables were REBUILT
    and nothing narrower. The executables *can* be examined -- the villager
    label field appears 475 times as a 4-byte immediate in the
    behaviour-patches build -- but **that signature does not discriminate**:
    B184 predates the fix and carries the identical 475. A marker both builds
    share proves nothing, so no binary check separating this build from the
    unfixed one was ever found. **Static evidence alone could not close this;
    only play could.**
  - **Claims this entry used to make, recorded rather than quietly removed.**
    Earlier drafts said the fix was "present in the emitted C++ *and in the
    shipped executables*", and that the defect held only "until B185" — a
    runtime boundary nobody had observed. **Both were unsupported when made.**
    The play confirmation above has since borne the second one out, but that
    does not retroactively make it evidenced at the time -- it was asserted
    from build evidence that could not establish it, and it happened to be
    right. They are noted here because a reader seeing only the corrected text
    cannot tell which claim was withdrawn, and because each is a conclusion
    someone would otherwise reach again from the same evidence: a
    whole-executable hash change shows a relink rather than a feature, and a
    fix being built is not the same as a defect being over.
- The **Yoga Equipment** has its own action, labelled **Doing yoga**.
- Villagers choose the Home Gym and Yoga actions on their own in normal weather and Sunny, like working out itself.
- The **Ping-Pong Table** has its own action, labelled **Playing ping-pong**.
  Villagers choose it on their own, and only while a ping-pong table is placed
  -- the candidate carries the table's own content-map object, so raising how
  often it is offered cannot make anyone play in a house without one. **B196
  raised that frequency from 450 to 3000, matching the Pool Table it was cloned
  from.** At 450 it was offered roughly a seventh as often as pool, which in
  play read as villagers ignoring the table. Both the visible and the invisible
  table count, since availability follows the object each map declares rather
  than the item id. The weight change is verified in the compiled code
  **and confirmed in play** (2026-09-24): the owner reports villagers choosing
  the table on their own at the raised frequency.

Each borrows its base-game counterpart for *animations and duration only* --
those are deliberately unchanged, and reusing them is the point. What is not
borrowed is identity: every one of these carries its own behaviour, so it is
never a branch inside somebody else's.

Two things follow, and both are worth stating plainly because they are what
makes this safe:

- **Stock furniture is untouched.** A stock Treadmill and a stock Pool Table
  behave exactly as they did before, with their own actions and their own
  labels. Nothing about them changes.
- **Nothing is gated on owning an item.** Every base-game action stays
  available to every villager exactly as before. Owning one of these items
  *adds* its action and takes nothing away; an action simply does not fire when
  its own item is not placed, so it happens at that item rather than being a
  reward for buying it.

Before this, three of these items borrowed a base-game action wholesale and
swapped the label once the villager's linked furniture turned out to be the
added one, and the Home Gym System had no action at all -- the Yoga Equipment it
was modelled on consults no furniture in the base game, so the gym could be
bought and placed and never used by anyone.

A separate fault, reported from live play on B180, kept even the label swap from
working: villagers at the Ping-Pong Table were still labelled "Playing pool".
Recovering which item a villager was at went through a point the game hands back
for a different purpose -- the tile a villager stands on to *use* something, not
the item's own footprint -- and testing that point against the footprint asks
"which furniture is the villager standing inside". For anything you stand
beside, a table included, the answer is "none", so the check reported "not that
item" for every item, every time. Each placement carries a unique handle that
the game returns alongside the match, and the record is now found by that
handle, which also keeps two tables of the same kind apart.

**Labels on the shared stock machines**

The Exercise Bike still shares its donor object with the stock Treadmill, so a
villager who reaches the bike through the stock Treadmill behaviours is
relabelled there: walking says **Using the exercise bike** and running says
**Doing high-intensity cycling**. The item is identified from the placement
record under the villager's own feet, so a villager on a stock Treadmill keeps
the stock treadmill labels even when a bike stands next to it. The Ping-Pong
Table no longer needs this: it has its own content-map object, so the stock
Pool Table behaviour only ever reaches a genuine pool table, and **Playing
ping-pong** comes from the table's own action described above.

**Superseded 2026-09-29 -- recorded rather than deleted.** Until this date the
README carried a second copy of the "Made autonomously selectable" and "Label
variations" sections at this point, word for word, followed by a section
titled "Labels for the added furniture". That section said the Ping-Pong Table
*borrows the Pool Table's behaviour* and is relabelled by a wrapper that looks
at which table the villager walked to. **That describes the arrangement before
PR #174 and is wrong for current builds:** the Pool Table wrapper
(`VF2RandomPooltableLabel`) now deliberately classifies nothing and leaves the
stock label alone, and the ping-pong caption is applied only by the table's own
action. It also said the bike was identified "by reading the placed furniture
record the villager linked to"; the current test is the placement under the
villager's feet, adopted after the linked-furniture probe put the bike's
caption on a nearby Treadmill in play.

**Substantive changes**

These three do more than change eligibility or wording:

- **Hammock rest** (`0x23`) is retargeted to a helper that builds its own plan sequence rather than reusing the native one. It links to the hammock, picks the getting-in pose and sleep animation strip to match the placed hammock's orientation, then rests for a randomised interval. Only normal weather and Sunny (the sun-beam weather Bottled Tropical Sunshine produces) allow it; Foggy, Raining, Stormy and Snowing do not. (The game's own code calls these two weathers "Sunny" and "Cloudy"; that internal "Cloudy" is the sun-beam weather, not fog.) The manual hammock drop (`0x24`) is retargeted too, for the base and the invisible hammock alike: it settles with the native drop's own orientation table and then sleeps for the same long interval, so a dropped villager rests like one who chose the hammock themselves.
- **Six-child private romantic time.** Stock `theMainScene::HandleDropOnVillager` refuses the drop when the family is full. That refusal is replaced with a jump to the same target every passing gate already uses, so an opposite-sex spouse pair at six children runs the ordinary romantic sequence — stock cooldown included — instead of being turned away. No cave and no reproduced instructions; the seven refusal bytes are simply unreachable, and the age and same-gender gates above are untouched.
- **Manual computer drop.** When a drop on a computer would have produced ordinary web browsing, a coin flip switches it to playing a video game instead. The stock email, repair, career-work and sickness computer routes are reserved before that point and are not affected, and no autonomous candidate weight changes.

## Source layout

- `src/offline_vf2_patcher.py` - command-line patcher and validation/apply/restore engine.
- `src/offline_vf2_patcher_gui.py` - Tkinter GUI, plus its icon assets under `src/assets/`.
- `src/vf2_tools_gui.py`, `src/vf2_save_backup.py`, `src/vf2_rename_family.py`, `src/vf2_save_reader.py`, `src/vf2_how_to_use.py` and `src/vf2_how_to_use.json` - the GUI's Tools tab, Back Up / Restore Saves, Rename Family and the How to Use guides.
- `src/vf2_genealogy.py`, `src/vf2_family_history.py`, `src/vf2_tree_memory.py`, `src/vf2_sex_changes.py`, `src/vf2_family_tree.py`, `src/vf2_family_tree_window.py`, `src/vf2_member_info.py`, `src/vf2_relationships.py`, `src/vf2_tree_editor_tools.py`, `src/vf2_line_colours.py`, `src/vf2_gdiplus.py` and `src/family_tree_backgrounds/` - the Family Tree Maker.
- `tests/` - the patcher, exporter, and GUI test modules that run against `src/`.
- `work/` - the reverse-engineering and build tree: disassembly dumps, analysis and
  export scripts, and the full test suite the shipped tools are synced from.
  `work/export_offline_patch_bundle.py` is the self-contained release-bundle exporter
  and the source of truth for the GUI's setting list; `work/vf2_crash_capture.py` is the
  exact-build dump/log validation and IDA handoff helper; `work/patch_mobile_furniture_pack.py`
  is the native VF2 build/patch pipeline; `work/test_*.py` holds the source, binary-contract,
  exporter, runner, and GUI tests.
- `work/assets/holiday_collectibles/` - curated Holiday Ornament source art and reproducible runtime assets.
- `patcher_assets/optional_patches/` - checked-in source art and audio for the optional asset patches.
- `runtime/word-lists/` - the word lists used to break Thai, Lao, Khmer and Burmese lines between words on a Windows
  without `icu.dll`. They are ICU 77-1's own (ICU, Unicode, Inc. and others; the Lao word list by Brian Eugene Wilson
  and Robert Martin Campbell; the Myanmar Karen Word Lists; Libtabe and IPADIC for Chinese and Japanese), under the
  Unicode licence and the notices in `runtime/word-lists/ICU-LICENSE.txt`, which ships with them.
- `runtime/fonts/` - the bundled fonts the Unicode text DLL loads for the game only, as the last fallback for
  characters no Windows font has: Noto Sans Cuneiform 2.001 and Noto Serif Tangut 2.170 (Google, SIL Open Font
  License 1.1), GNU Unifont 18.0.01 and Unifont Upper (Roman Czyborra, Paul Hardy and others; OFL 1.1 or GPL 2+ with
  the font embedding exception) and Last Resort High-Efficiency 18.000 (Unicode, Inc., Apple; OFL 1.1), with their
  licence texts and the Unicode licence of the Unicode 18.0 Character Database the tables are made from.
  `runtime/fonts/README.md` lists each source, version, SHA-256 and how it was verified.
- `data/vf2/` - target-identity records, build matrices, furniture/image tables, and the native contracts the tests pin.
- `docs/offline-patcher.md` - technical patcher documentation.
- `docs/villager-behavior-plans.md` - behavior ID and label-family reference.
- `docs/Transparency Log.txt` - implementation and verification disclosures.
- `docs/REQUEST_LEDGER.md` - durable shipped/partial/unverified/deferred request
  inventory and release-completeness gate.
- `docs/discoveries.md` and `docs/TODO.md` - reverse-engineering evidence and remaining manual checks.

## Development

The project is designed to be self-contained. Do not add dependencies on Downloads, Desktop, OneDrive, or another private repository. Build outputs, extracted payloads, executables, caches, and archives stay out of Git and are distributed only through the latest GitHub Release.

Run the Python test modules from the repository root with a compatible Python 3 interpreter, for example:

```powershell
python -m unittest tests.test_offline_vf2_patcher tests.test_export_offline_patch_bundle tests.test_offline_vf2_patcher_gui
```

The `work/` tree keeps the wider suite, including the native build pipeline and
binary-contract tests:

```powershell
python -m unittest work.test_offline_vf2_patcher work.test_export_offline_patch_bundle work.test_offline_vf2_patcher_gui work.test_patch_mobile_furniture_pack
```

To run both suites in parallel (one pytest process per file, 12 at a time; failures are re-run alone and only
those that still fail count):

```powershell
python scripts\run_tests_parallel.py              # ordinary run: the slow release-only tests skip
python scripts\run_tests_parallel.py --release    # the run before a release must use --release
```

The release-only tests are listed in `scripts/release_only.py`; plain `pytest` skips them too unless given
`--release` (or `VF2_RELEASE=1`). CI runs `pytest tests/ --release` as one job. The tests that share files
in the checkout, the measured timings, and running the matrix build and the other release steps in parallel
(`work/build_matrix_parallel.ps1`, `work/release_parallel.ps1`) are in `docs/parallel-tests.md`.

### Live checks: everything outside Documents\LDW

Every live check runs through `tools/vf2_live_check.py` (the owner, Q65: "VF live tests keep everything outside
Documents\LDW (Documents redirected to a scratch folder)"). It copies the patched game folder into
`<scratch>\Game` (the source is only read), picks `<scratch>\Documents` as that copy's Custom Save Folder (its
`Virtual Families 2 Patcher Files\VF2 Save Folder.txt`), and runs the copy with TEMP and TMP at `<scratch>\Temp`.
The save folder companion then answers every Documents lookup of the game's process with `<scratch>\Documents`, so
the saves, `ldwLog.txt` and every companion's files land in `<scratch>\Documents\LDW\<exe name>`. A per-process
USERPROFILE override is not used: the game resolves Documents from the user's shell folders, so the harness could not
prove it.

```powershell
python tools\vf2_live_check.py --game <patched game folder> --scratch <scratch folder> --plan
python tools\vf2_live_check.py --game <patched game folder> --scratch <scratch folder> [--companion "runtime\build\VF2 Save Folder.dll"]
```

`--plan` prints every path it would write and the launch, and writes nothing. A playtest build
(`work/build_playtest.ps1`) has no patcher step and so no companion: pass the built one with `--companion`
(`runtime\native\build_save_folder.bat`); it is copied into the scratch copy only. The harness asks Windows where the
real Documents is at run time and **refuses** (exit 2, nothing copied or launched) when it cannot prove the redirect:
no Documents found, a scratch folder that is or overlaps Documents or the game folder (or holds files it did not
make, or, reused, holds a link, a junction or a hard-linked file the copy would write through), a save root the companion could not use, an executable without the Custom Save Folder loader (built before
it), or no companion. While the game runs it **stops it at once** (exit 3) if the companion is not loaded within
`--proof-seconds`, if the companion's log changes at all (it logs only when it cannot redirect; a log past 256 KiB is
emptied first, so a shorter log counts), or if the real `Documents\LDW` or any file or folder in the real
`Documents\LDW\<exe name>` changes (every name, size and time there is compared at each check: an overwritten file
changes no folder's time); after the run it makes the same comparison once more (read only).
`tests/test_live_check.py` checks all of it without launching the game.

Three suites exist in both `work/` and `tests/`, and a test asserts the two
copies stay identical -- `tests/` differs only in importing the shipped `src/`
copy rather than `work/`. Editing one and not the other fails with "has drifted
from"; sync the pair rather than editing either alone.

Run `build_matrix.ps1` with a clean Windows `PATH`. The link step's
`build_b119.bat` counts lines with `findstr ... | find /C /V ""`, which needs
Windows' `find.exe`. Launched from a shell whose `PATH` puts a Unix toolchain
first -- Git Bash, MSYS, WSL interop -- Unix `find` runs instead, reads `/C` and
`/V` as paths, and walks the filesystem indefinitely. The build then sits at
100% CPU with an empty log while thousands of output files are already on disk,
so it looks exactly like healthy progress; counting output directories reports
success. Count linked executables instead, and set
`$env:PATH = 'C:\Windows\system32;C:\Windows;C:\Windows\System32\Wbem'` in the
launcher.

Generated C is the artifact that counts, not the Python that writes it. Some
templates interpolate as f-strings and others are raw strings carrying named
`__VF2_*__` placeholders substituted afterwards, so mixing the two conventions
emits a placeholder literally while every source-reading test still passes.
Compile the single generated file (`cl /c /EHsc`) after changing it, and read
route coverage out of `work/patched_mobile_furniture_pack_objs/*.cpp` rather
than the generator. Text written with `encoding="ascii"` -- the bundle's
patcher README among it -- fails at export time and nowhere earlier, so assert
against a bundle you actually wrote.

The `work/` binary-contract tests additionally need the gitignored local build
support directories (`work/desktop_obj_files`, `work/vanilla_runtime_payload`,
`work/generated_import_libs`, `work/desktop_runtime_dlls`); without them those
tests fail on missing inputs rather than on a real regression.

A build still cannot be reproduced from source alone. 635 runtime images -- most
of the VillagerBodies frames, the mobile furniture art, and the upgrade icons --
reach a build only by inheriting from a previous build output. All 635 are now
preserved under `patcher_assets/inherited_runtime_images`, so they can no longer
be lost, and the build restores them from there (`restore_preserved_inherited_art`,
since PR #86), failing closed on a missing, corrupt or undigested file -- the
B196 build manifest shows 540 of 540 runtime images present; the other 95 are
editing sources that are never installed. **Corrected 2026-09-29:** this said
"no build consumes them from there yet". Of those, 574 previously
existed in no tracked location at all; the other 61 were already tracked
elsewhere and only their runtime copies arrived by inheritance. `work/build_playtest.ps1` takes that
predecessor with `-PreviousBuildDir` and checks both it and the produced build
against the recorded inventory in `data/vf2/inherited-only-images.json`.
Omitting the flag does not reliably produce an unseeded build: the generator
also scans `outputs/` for an older one, and whichever seed it resolves is
reported after generation. Before PR #86 a build that inherited from nothing
was missing all 635 and said so in red; it now takes them from the preserved
store instead.

The GUI modules need a Python build with `tkinter` available.
