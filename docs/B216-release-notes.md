# VF2 B216 release notes

**This is a full release.** It carries everything B215 had, plus the changes below (#806, #807). Please try it on a copy of your families, and report anything that looks wrong.

**The patcher bundle.**
- **The 32 executables are the same as B215's, byte for byte.** Only their file name says B216.
- **One companion DLL changed**, the one for the Save Folder window (`VF2 Save Folder.dll`). The others are B215's own files.
- **The 4x HD art is now one download instead of two.** Every HD picture is the same as B215's, and the 2x art is still inside the patcher zip.

**B216 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B216`, because Virtual Families 2 names its save folder after the executable. See "Keeping your B215 families" below.

No setting was added or removed, and no default changed: 84 settings, 53 on and 31 off in Default Patches. The game itself plays the same as B215.

## How to install the HD art

**2x: nothing to install.** The 2x art is already inside `VF2-B216-Release.zip`. Skip to step 5 and choose **2x HD Graphics**.

**4x: add one extra download to the patcher's folder, not the game's folder.**

1. Unzip `VF2-B216-Release.zip` if you haven't yet.
2. Download `VF2-B216-Release-HD-Art-vf2-4x.zip` from the bottom of this page. Unzipped, it needs about 2.1 GB of space.
3. Extract it straight into this folder, the one that holds `manifest.json`:

   `VF2-B216-Release\Virtual Families 2 Fun Patcher Files`

   - In Windows, right-click the zip and choose **Extract All**. Windows suggests a new folder named after the zip: **change that** to the `Virtual Families 2 Fun Patcher Files` folder above.
   - The zip already holds a folder named `hd_art` with a `4x` folder in it. **Keep those folders as they are.** They join the `hd_art` folder that is already there, so `4x` ends up next to `2x`. If Windows asks about merging folders, say yes.
4. Check that it looks like this. The pictures sit loose inside `4x`, with no more folders in it:

   ```
   VF2-B216-Release
   ├─ Launch_GUI.bat
   └─ Virtual Families 2 Fun Patcher Files
      ├─ manifest.json
      └─ hd_art
         ├─ 2x    (already there)
         └─ 4x    (7,321 files: listing.json and the pictures)
   ```

5. Open `Launch_GUI.bat` (close it first if it was open). On the **Upscaling** tab, set **HD Graphics** to **4x HD Graphics**. On the **Patches** tab, keep **Fix Vanilla Game Bugs** ticked.
6. Click **Enable/Disable Patches**, even if you patched before. The patcher puts the art into the modded game for you.

**If it says "4x HD Graphics (art not downloaded: ...)"**, some art is missing or in the wrong place, and HD Graphics stays off until that is fixed. The usual causes:

- The zip was not extracted, or not all of it was.
- The art went into a folder named after the zip, such as `Virtual Families 2 Fun Patcher Files\VF2-B216-Release-HD-Art-vf2-4x\hd_art\4x`. Move its `hd_art` folder up into `Virtual Families 2 Fun Patcher Files`.
- The pictures were put loose into `Virtual Families 2 Fun Patcher Files`, without the `hd_art\4x` folders.
- The art was put into the game's folder. The modded game has a folder with a similar name, `Virtual Families 2 Patcher Files`. Don't put anything there yourself.

## Choose where the game keeps its saves and files: Save Folder

Tools tab, **Save Folder...** lets you pick your own folder for each patched copy of the game, on any drive. The game then keeps its saves there, and the patcher keeps its logs, backups and other files for your families there too. It was already in B215. B216 makes it safer:

- **Drives you can't write to are noticed.** If the folder can't be saved to when the game starts, the game saves in Documents for that session and tells you once. Before, saving could fail without a word.
- **You are warned before newer saves are left behind.** Say your drive was unplugged and the game saved in Documents instead. If you then switch to a different folder, the patcher tells you about the newer saves and what to do.
- **Nothing is skipped quietly.** If part of the folder can't be read, the switch stops and says so. Before, those files were left out.
- **The game's message is in your language** when your translation includes it.

How to use it:

1. Patch your game with B216 first.
2. Close the game. On the **Tools** tab, click **Save Folder...** and choose your patched game.
3. Click **Change...** and pick a folder. Your files are copied there and checked, and the originals stay where they were.
4. Start the game. Your saves are in `<your folder>\LDW\<game name>`.

## Keeping your B215 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B215` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B216`. That includes the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders.

If B215 was already using your own save folder, do the same inside that folder's `LDW` folder. Then open B216's Save Folder window and pick the same folder for B216.

## Checks and downloads

The release page lists the checks run on the finished files, what has not been tried in a running game, and each download with its size and SHA-256.
