# VF2 B214 release notes

**This is a full release.** It carries everything B213 had, plus the changes below (#675 and #798 to #802). Everything in it is proven by the build and the tests. Please try it on a copy of your families, and report anything that looks wrong.

**The patcher bundle.**
- **The 32 executables are the same as B213's, byte for byte.** Nothing in the executables' own code has changed since. Only their file name says B214.
- The companion DLLs are all rebuilt, with the compiler's strictest warnings on (/W4 /WX) and 0 warnings, and the bundle is exported from the same commit.
- HD Graphics' 2x art ships inside the patcher zip. The 4x art is in two separate downloads (see "Download"). **Every HD picture is the same as B213's.**

**B214 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B214`, because Virtual Families 2 names its save folder after the executable. See "Keeping your B213 families" below.

No setting was added or removed, and no default changed: 84 settings, 53 on and 31 off in Default Patches.

## Faster popups, screen changes and saves (#675)

- **Popups with long or non-English text** no longer work out where each line breaks again for every frame. In the tests' measurements a long Japanese event went from about 2.1 to 0.4 thousandths of a second per frame. Plain English was fast already and is unchanged.
- **Skin tones:** your family's toned pictures are made in the background after a save loads, instead of in a screen's first frame. Every picture is the same as before, pixel for pixel.
- **Family History and Family Statistics** no longer read every history file again for each popup or save. Saving with ten full history files took about half the time.
- **Furniture Layering** finds each piece's step directly instead of searching the whole list every frame.
- **Saves:** the patches' own save files are still written safely (a temporary file, then a swap), with one slow extra step removed.
- **Checked in a running game:** a copy with these DLLs and one without ran equally smoothly (about 21 frames a second) with a new one-person family, and nothing looked different. The gains above are the tests' own measurements; a large family with a long history has not been compared in a running game.

## Last Names window: wrong last names are marked and can be fixed (#799)

- **Wrong last names are marked.** A last name your family's rules do not give is marked beside its box with the one they do ("the rule gives Hopkins", or "Hopkins or Ali" under 50:50), and counted.
- **New button: Fix wrong last names.** It puts them right, parents before children. Check Saves & Logs lists the same people in a note.
- **A name you gave is never called wrong**, and that follows the person when you rename them later.
- **None for all**, and **Sort by** family tree, alphabetical, arrived at top or age. People with no last name are highlighted.
- **"'Ann' is a last name" tick.** Unticked, "Mary Ann" is one first name.
- Not judged: names drawn at random, founders, spouses, an adopted child whose couple is not recorded, and a name that would not fit.

## Repair Saves & Logs: missing Birth, Arrived and Marriage records (#801)

- **Someone who was born, adopted or married in while the Family History log was off can now get the record they never had**, when your save says how they joined. It is marked "Recorded afterwards", with no date, age or father, because the save keeps none of those.
- Nothing is guessed. People the save does not say it of, and people of the same name who cannot be told apart, are listed in Check Saves & Logs and nothing is written for them.
- Nobody gets a second record: names are followed through later renames, short names and sex changes.

## Long family names (#802)

- A family name too long for the game's own box is kept whole and shown in the game as a short form. **Rename Family and Copy Player Slot now say so**, with the short form the game will show.

## Fixed: Move Player Slot in a deep save folder (#800)

- On a PC where Windows long paths are off, Move Player Slot refused with "These files are read-only" though none was. Fixed.
- **Also fixed:** Apply in the Last Names window dropped a parent's own rule once they had died. It stays now, because it was the rule at their children's births (#799).

## Behind the scenes

- Tests: the deep save folder test for custom events no longer hangs (#798).

## Keeping your B213 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B213` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B214`. That includes the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders.

If you want B214 to use your own save folder, copy the B213 files as above first. Then pick the folder in the Save Folder window, and the switch copies everything there.

## Checks and downloads

The release page lists the checks run on the finished files, what has not been tried in a running game, and each download with its size and SHA-256.
