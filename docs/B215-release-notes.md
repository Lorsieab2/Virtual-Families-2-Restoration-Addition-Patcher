# VF2 B215 release notes

**This is a full release.** It carries everything B214 had, plus the change below (#804). Please try it on a copy of your families, and report anything that looks wrong.

**The patcher bundle.**
- **The 32 executables are the same as B214's, byte for byte.** Only their file name says B215.
- **One companion DLL changed**, the one that draws HD Graphics (`vf2sharp_b200.dll`). The others are B214's own files.
- HD Graphics' 2x art ships inside the patcher zip. The 4x art is in two separate downloads (see "Download"). **Every HD picture is the same as B214's.**

**B215 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B215`, because Virtual Families 2 names its save folder after the executable. See "Keeping your B214 families" below.

No setting was added or removed, and no default changed: 84 settings, 53 on and 31 off in Default Patches. If you do not use HD Graphics, B215 plays the same as B214.

## HD Graphics at 4x is fast in the house (#804)

- **The slow house at 4x is fixed.** HD Graphics keeps its pictures under a memory limit. The house at 4x needs more than the limit, so the game let go of pictures it had just drawn and loaded them again every frame.
- Pictures on the screen now stay loaded, and only ones not drawn lately are let go. Pictures on the screen can still be let go if the game's memory is nearly used up.
- **Measured in the house on one PC:** about 21 frames a second at 4x, the same as at 2x. B214 gave 8 to 18 there.
- At 4x the game now uses more graphics memory, up to about 1.5 GB in that test. If 4x is slow on your graphics card, choose 2x on the Upscaling tab.

## Keeping your B214 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B214` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B215`. That includes the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders.

If you want B215 to use your own save folder, copy the B214 files as above first. Then pick the folder in the Save Folder window, and the switch copies everything there.

## Checks and downloads

The release page lists the checks run on the finished files, what has not been tried in a running game, and each download with its size and SHA-256.
