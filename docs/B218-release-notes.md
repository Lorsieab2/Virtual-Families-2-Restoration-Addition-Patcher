# VF2 B218 release notes

**This is a full release.** It carries everything B217 had, plus the two changes below (#814, #816). Please try it on a copy of your families, and report anything that looks wrong.

**The patcher bundle.**
- **The 32 executables are the same as B217's, byte for byte.** Only their file name says B218.
- **One companion DLL is new** (`vf2likes_b200.dll`, your own likes and dislikes) and one changed (`vf2outfits_b200.dll`, which starts it). The others are B217's own files.
- **The HD art is the same as B217's, pixel for pixel, and the 4x art is now inside the patcher download too.**
- **Two small DLLs are new for the patcher itself** (`hdart_x64.dll` and `hdart_x86.dll`, made from Google's libwebp). They unpack the HD art. The game never loads them.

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

## HD art: everything is in the one download

**There is no art to download or move any more.** The 2x and 4x art are both inside `VF2-B218-Release.zip` (#816). You only need to turn HD Graphics on:

1. Unzip the whole `VF2-B218-Release.zip`, and keep its folders as they are. The art is already in the right place:

   ```
   VF2-B218-Release
   ├─ Launch_GUI.bat
   └─ Virtual Families 2 Fun Patcher Files
      ├─ manifest.json
      ├─ hdart_x64.dll, hdart_x86.dll    (these unpack the art)
      └─ hd_art
         ├─ 2x.hdart
         └─ 4x.hdart
   ```

2. Open `Launch_GUI.bat`. On the **Upscaling** tab, set **HD Graphics** to **2x HD Graphics** or **4x HD Graphics**. On the **Patches** tab, keep **Fix Vanilla Game Bugs** ticked.
3. Click **Enable/Disable Patches**, even if you patched before. The patcher unpacks the art into the modded game for you, so don't copy anything into the game's folder yourself.

What changed:

- **Each scale is now one packed file** instead of thousands of pictures, which is how both fit under GitHub's 2 GB limit for a download. Every pixel of every picture is the same as before.
- **Fixed: HD Graphics could not be installed on a PC without Pillow**, an add-on that Python doesn't come with. Patching with HD Graphics on stopped with "No module named 'PIL'". B217 and earlier with HD Graphics have this problem. HD Graphics now needs nothing but Python.
- If the patcher can't unpack the art on your PC, it says why and leaves HD Graphics off, and the rest of your patches still go in.

## Keeping your B217 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B217` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B218`. That includes the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders.

If B217 was already using your own save folder, do the same inside that folder's `LDW` folder. Then open B218's Save Folder window and pick the same folder for B218.
