# VF2 B218 release notes

**This is a full release.** It carries everything B217 had, plus the change below (#814). Please try it on a copy of your families, and report anything that looks wrong.

**The patcher bundle.**
- **The 32 executables are the same as B217's, byte for byte.** Only their file name says B218.
- **One companion DLL is new** (`vf2likes_b200.dll`, your own likes and dislikes) and one changed (`vf2outfits_b200.dll`, which starts it). The others are B217's own files.
- **The HD art is the same as B217's.**

**B218 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B218`, because Virtual Families 2 names its save folder after the executable. See "Keeping your B217 families" below.

One setting is new, **Custom Stuff: Your Own Likes and Dislikes**, on by default. No other setting or default changed: 86 settings, 55 on and 31 off in Default Patches.

## Your own likes and dislikes

**Custom Stuff** (Tools tab, **Custom Stuff...**) has a new **Likes and Dislikes** tab, next to your names.

1. Patch your game with B218 first. **Custom Stuff: Your Own Likes and Dislikes** is ticked in Default Patches.
2. Close the game. Open **Custom Stuff...**, go to **Likes and Dislikes**, and type or paste one word or short phrase a line, up to 16 letters each. **Import...** reads a .txt file.
3. If you want, give a line an effect: click it and pick one of the game's own likes under **Effect of the selected line**. The line then reads like `racing = running`.
4. Press **Check** to see which lines can't be used and why, then **Save**. They are used from the game's next start. You don't have to patch again.

What to expect:

- **They are extra.** None of the game's likes and dislikes is taken away, and each of yours is as likely as each one on the game's own list. Each line can turn up as a like or as a dislike. How many a person gets is unchanged.
- **Who gets them:** everyone new: babies, spouses, adopted children and a new family's first person. People already in your families keep theirs.
- **Effects:** with `racing = running`, someone who likes racing runs, as with the game's own "running". A line with no effect is only shown.
- **Where they show:** the Details and Adoption screens, and the patcher's Game Mechanics family pages.
- **Your save holds only the game's own likes and dislikes.** Which of yours each person has is kept in a small file next to the save (`Data\Custom Likes`, in the patcher's save data). If you turn the setting off, or that file is lost, each of yours shows as one of the game's own.
- **With no lines of your own, the game plays as before.**
- **When you move to a newer patcher later**, it picks up the likes and dislikes your patched game already has.
- **It needs Fix Vanilla Game Bugs on**, which is also the default.

## How to install the HD art

**2x: nothing to install.** The 2x art is already inside `VF2-B218-Release.zip`. Skip to step 5 and choose **2x HD Graphics**.

**4x: add one extra download to the patcher's folder, not the game's folder.**

1. Unzip `VF2-B218-Release.zip` if you haven't yet.
2. Download `VF2-B218-Release-HD-Art-vf2-4x.zip` from the bottom of this page. Unzipped, it needs about 2.1 GB of space.
3. Extract it straight into this folder, the one that holds `manifest.json`:

   `VF2-B218-Release\Virtual Families 2 Fun Patcher Files`

   - In Windows, right-click the zip and choose **Extract All**. Windows suggests a new folder named after the zip: **change that** to the `Virtual Families 2 Fun Patcher Files` folder above.
   - The zip already holds a folder named `hd_art` with a `4x` folder in it. **Keep those folders as they are.** They join the `hd_art` folder that is already there, so `4x` ends up next to `2x`. If Windows asks about merging folders, say yes.
4. Check that it looks like this. The pictures sit loose inside `4x`, with no more folders in it:

   ```
   VF2-B218-Release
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
- The art went into a folder named after the zip, such as `Virtual Families 2 Fun Patcher Files\VF2-B218-Release-HD-Art-vf2-4x\hd_art\4x`. Move its `hd_art` folder up into `Virtual Families 2 Fun Patcher Files`.
- The pictures were put loose into `Virtual Families 2 Fun Patcher Files`, without the `hd_art\4x` folders.
- The art was put into the game's folder. The modded game has a folder with a similar name, `Virtual Families 2 Patcher Files`. Don't put anything there yourself.

## Keeping your B217 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B217` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B218`. That includes the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders.

If B217 was already using your own save folder, do the same inside that folder's `LDW` folder. Then open B218's Save Folder window and pick the same folder for B218.
