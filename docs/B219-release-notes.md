# VF2 B219 release notes

**This is a full release.** It carries everything B218 had, plus help with installing Python. No setting or default changed: 86 settings, 55 on and 31 off in Default Patches.

**The patcher bundle.** The 32 executables, the companion DLLs and the HD art are the same as B218's, byte for byte. Only the executables' file name says B219.

**B219 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B219`, because Virtual Families 2 names its save folder after the executable. **Nothing in the game itself changed, so if you already play B218 you can stay on it.** To move, see "Keeping your B218 families" below.

## Python

- **No Python on your PC? The patcher now offers to install it.** `Launch_GUI.bat` says Python is missing and asks before it installs Python 3.13, with Windows' own installer (winget). If your PC doesn't have winget, or you answer N, it shows where to download Python yourself. The Apply file does the same.
- **One optional add-on, numpy:** `Launch_GUI.bat` offers it once. It makes the picture preview on the Upscaling tab bigger and faster. Everything else works without it, and it changes nothing in the game. If you answer N, it doesn't ask again.
- **Nothing is installed unless you answer Y.**
- **Want it gone again later?** Run the new `Uninstall_Python.bat`, next to `Launch_GUI.bat`. It asks about numpy and Python separately, and removes only what the patcher itself installed. A Python or numpy you already had is left alone. Your games, saves and patched games stay as they are.

## HD art

The 2x and 4x art are both inside `VF2-B219-Release.zip`, as in B218. There is no art to download or move:

1. Unzip the whole `VF2-B219-Release.zip`, and keep its folders as they are.
2. Open `Launch_GUI.bat`. On the **Upscaling** tab, set **HD Graphics** to **2x HD Graphics** or **4x HD Graphics**. On the **Patches** tab, keep **Fix Vanilla Game Bugs** ticked.
3. Click **Enable/Disable Patches**, even if you patched before.

## Keeping your B218 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B218` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B219`. That includes the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders.

If B218 was already using your own save folder, do the same inside that folder's `LDW` folder. Then open B219's Save Folder window and pick the same folder for B219.
