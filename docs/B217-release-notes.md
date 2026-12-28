# VF2 B217 release notes

**This is a full release.** It carries everything B216 had, plus the changes below (#810, #811). Please try it on a copy of your families, and report anything that looks wrong.

**The patcher bundle.**
- **The 32 executables are the same as B216's, byte for byte.** Only their file name says B217.
- **One companion DLL is new** (`vf2custom_b200.dll`, your own names) and three changed (`vf2outfits_b200.dll`, which starts it, `vf2lastnames_b200.dll`, which can draw your last names, and `vf2sharp_b200.dll`, the AI 4K filter below). The others are B216's own files.
- **The HD art is the same as B216's.**

**B217 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B217`, because Virtual Families 2 names its save folder after the executable. See "Keeping your B216 families" below.

One setting is new, **Custom Stuff: Your Own Names**, on by default. No other setting or default changed: 85 settings, 54 on and 31 off in Default Patches.

## Your own names: Custom Stuff

Add your own first names and last names to the game. Tools tab, **Custom Stuff...** opens the window.

1. Patch your game with B217 first. **Custom Stuff: Your Own Names** is ticked in Default Patches.
2. Close the game. Open **Custom Stuff...** and type or paste your names, one a line. There is a list for male first names, one for female first names and one for last names. **Import...** reads a .txt file.
3. Press **Check** to see which names can't be used and why, then **Save**. Your names are used from the game's next start. You don't have to patch again.

What to expect:

- **Your names are extra names.** None of the game's names is replaced, and each of yours is as likely as each name on the game's own list. The game makes up about half of its names from syllables, and those stay as they are.
- **Who gets them:** babies, adoption candidates and everyone else the game names from its list.
- **Last names** need **Last Names** on, which is also the default. A last name that doesn't fit after someone's first name is not given to them.
- **It needs Fix Vanilla Game Bugs on**, which is also the default.
- **Letters:** a first name can have up to 10 letters and a last name up to 12. Accented letters such as é are fine. Other alphabets work for first names while **Render Unicode with In-Game Fonts** or **Use Unicode Font** is on.
- **AI Help** writes a ready-made prompt you can paste into any AI chat to get a list of names in the game's style.
- **With no names of your own, the game plays as before.** Family members who already have a name keep it.
- **When you move to a newer patcher later**, it picks up the names your patched game already has.

## AI 4K filter

The part of the patcher that makes and previews AI 4K pictures is updated (kit 7.1 to 7.4, shared with the other LDW patchers). In 125 test pictures the filter in the game gives exactly the same picture as before.

## How to install the HD art

**2x: nothing to install.** The 2x art is already inside `VF2-B217-Release.zip`. Skip to step 5 and choose **2x HD Graphics**.

**4x: add one extra download to the patcher's folder, not the game's folder.**

1. Unzip `VF2-B217-Release.zip` if you haven't yet.
2. Download `VF2-B217-Release-HD-Art-vf2-4x.zip` from the bottom of this page. Unzipped, it needs about 2.1 GB of space.
3. Extract it straight into this folder, the one that holds `manifest.json`:

   `VF2-B217-Release\Virtual Families 2 Fun Patcher Files`

   - In Windows, right-click the zip and choose **Extract All**. Windows suggests a new folder named after the zip: **change that** to the `Virtual Families 2 Fun Patcher Files` folder above.
   - The zip already holds a folder named `hd_art` with a `4x` folder in it. **Keep those folders as they are.** They join the `hd_art` folder that is already there, so `4x` ends up next to `2x`. If Windows asks about merging folders, say yes.
4. Check that it looks like this. The pictures sit loose inside `4x`, with no more folders in it:

   ```
   VF2-B217-Release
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
- The art went into a folder named after the zip, such as `Virtual Families 2 Fun Patcher Files\VF2-B217-Release-HD-Art-vf2-4x\hd_art\4x`. Move its `hd_art` folder up into `Virtual Families 2 Fun Patcher Files`.
- The pictures were put loose into `Virtual Families 2 Fun Patcher Files`, without the `hd_art\4x` folders.
- The art was put into the game's folder. The modded game has a folder with a similar name, `Virtual Families 2 Patcher Files`. Don't put anything there yourself.

## Keeping your B216 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B216` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B217`. That includes the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders.

If B216 was already using your own save folder, do the same inside that folder's `LDW` folder. Then open B217's Save Folder window and pick the same folder for B217.

## Checks and downloads

The release page lists the checks run on the finished files, what has not been tried in a running game, and each download with its size and SHA-256.
