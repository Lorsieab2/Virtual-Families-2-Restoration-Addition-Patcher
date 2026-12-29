# VF2 B220 release notes

**This release fixes the visual bugs in B219, and brings Skin Tones back.** No setting or default changed: 86 settings, 55 on and 31 off in Default Patches.

## What was fixed

- **People who were only a head.** With HD Graphics on, the game could run out of room for the big picture that holds everyone's bodies, and then drew no body at all. That picture now needs far less memory.
- **Skin Tones did nothing from B213 to B219.** If you ticked it, the game played as if it were off. It works again. It is still off by default.
- **Thin lines through panels, and gray outlines around the menu's icons**, with HD Graphics on.
- **The name and age at the bottom left.** The box's frame covered the end, so "Zodiac Gosling, 35" lost part of its age. The text is now drawn over the frame. A name too long even for that ends in "...", and the age always shows.
- **The bank window.** "Approx. daily income from..." ran off the left edge with a long name. It now stays inside the window, and a name that is too long ends in "...".
- **Children's first names in the Family Tree.** The portraits covered them. Both lines of a child's name now sit below the portrait, on a slightly taller label.

## Updating from B219

1. Unzip the whole `VF2-B220-Release.zip`, and keep its folders as they are.
2. Open `Launch_GUI.bat`, pick the same settings as before, and click **Enable/Disable Patches**. The fixes are in the game's files, so B219 needs patching again.

**B220 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B220`, because Virtual Families 2 names its save folder after the executable. To bring your B219 families along, copy everything in `Documents\LDW\Virtual Families 2 - Modded B219` except the `Backups` folder into it. That includes the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders. If B219 was using your own save folder, do the same inside that folder's `LDW` folder, then pick the same folder in B220's Save Folder window.

## HD Graphics

The 2x and 4x art are both inside `VF2-B220-Release.zip`. There is no art to download or move. On the **Upscaling** tab, set **HD Graphics** to **2x HD Graphics** or **4x HD Graphics**. On the **Patches** tab, keep **Fix Vanilla Game Bugs** ticked.
