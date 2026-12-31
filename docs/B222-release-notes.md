# VF2 B222 release notes

**Custom events can now set every stat to an exact number, all the way down to 0, and health at 0 is a death.** The settings and their defaults are the same as in B221, with two new patches: Louder Pet Sounds, on by default, and Fraternal Twins/Triplets, off by default.

## Custom Events: every stat can be 0

- **Four new effects, "set to" a number from 0 to 100**: happiness, health, energy and Fed, for the family member in the picture or for everyone. They are in the game's Custom Event window, in the Custom Event Library and in the text files:

  ```
  Version: 3
  Happiness: set 0 person
  Energy: set 0 everyone
  Fed: set 0 person
  Health: set 0 person
  ```

- **Health set to 0 means they die**, the way anyone in the game dies: the game's own "has passed away" message, the mourning and the record in the Family History. It happens once the event is over, so a later page can still say their name.
- **If everyone dies**, the game says "Your family has been lost. You need to adopt someone new." You then adopt someone and go on in the same house, with the same money.
- **An event like that asks first.** When you pick it, the "at your own risk" question says that a family member can die.
- **Content Filters F01 and F03 still keep deaths out**: such an outcome is dropped while either is on.
- **Lowering health still stops at 1** (`Health: -20 person`), so your older events can't kill anyone. Lowering happiness and energy can now reach 0; before, they stopped at 1.

An event that comes by itself does not ask first. Write `Natural: no` in a deadly event's file if it should only happen when you pick it.

An event that uses "set to" starts with `Version: 3`. B221 and older leave the whole event out.

## Fraternal Twins/Triplets (added December 31, 2026, to this same version)

**Fraternal Twins/Triplets** is a new patch, off by default and ticked only in Owner's Defaults. In the original game every twin and triplet is a copy of the first baby. With this patch:

| Birth | Chance |
| --- | --- |
| Twins, identical / fraternal | 50% / 50% |
| Triplets, all identical | 50% |
| Triplets, two identical and one fraternal | 25% |
| Triplets, all fraternal | 25% |

- **A fraternal baby is a baby of its own** from the same two parents: its own sex, head, body, likes and dislikes. Twins and triplets come as often as before.
- **Skin Tones:** with **Same tone**, only identical babies share a tone. A fraternal baby gets its own from the parents.
- **Family History:** when the babies of a birth are not all identical, each Birth record says who is identical to whom.
- It works from the next pregnancy on. It needs **Fix Vanilla Game Bugs**; keep it ticked.

## Louder Pet Sounds (added December 31, 2026, to this same version)

**Louder Pet Sounds** is a new patch, on by default and ticked in Owner's Defaults. The dog, the cat, the hamster, the lizard and the spider are louder when you click them. They are the game's own sounds and still follow its sound volume; the turtle has none in this game. Untick it to get the original sounds back.

## What was fixed

- **"Collecting an item for the scientists" is now "Collecting another item"** (added December 30, 2026, to this same version). It is what a family member says when they pick up a collectible you already have. The original game has that line, left over from Virtual Villagers. **Fix Vanilla Game Bugs** changes it; keep it ticked.
- **Last names: every generation now follows the rules** (added December 30, 2026, to this same version). **Random last names...** gave each person in the earlier generations an unrelated name, a new rule did not reach them, and **Suggest by the rules** named only the living. Now, when you set a last name or pick another rule in **Last Names...**, everyone in the family tree follows, living and dead, from the oldest generation down, as in the Virtual Villagers patcher. Brothers and sisters share a name you give one of them. **To repair a family you already have:** open **Last Names...**, pick the family and its rule, click **Suggest by the rules**, then **Apply**. Names that will change show in red first.
- **The man with blond dreadlocks keeps his hair color** (added December 30, 2026, to this same version). On the darker skin tones, part of his dreadlocks took the skin's color.
- **The game may now use 4 GB of memory instead of 2 GB** (added December 30, 2026, to this same version). With 4x HD Graphics or 2x HD Graphics and a big house it ran short, and pictures were released and loaded again while you played. 64-bit Windows gives it the 4 GB; 32-bit Windows still gives 2 GB. Closing the game frees all of it.
- **HD Graphics is more careful with memory** (added December 30, 2026, to this same version). It now counts the pictures still waiting to load, so it can't take the memory the game itself needs. It should also show its art on Intel graphics whose driver refused it before; that was found by the Virtual Villagers Fun Patcher and is not tried on such a PC here.
- **The patcher says how much memory the game needs** (added December 30, 2026, to this same version). When you click **Enable/Disable Patches**, the question also shows what the game uses with your HD Graphics choice, how much memory this PC has and how much is free, and warns you if that may not be enough.

  | HD Graphics | Memory (RAM) in our test | Most, after a long time |
  | --- | --- | --- |
  | Disabled | about 0.6 GB | about 0.6 GB |
  | 2x | about 1.2 GB | up to about 3.0 GB |
  | 4x | about 1.4 GB | up to about 1.9 GB |

## Updating

Already have B222 from before? Download it again, unzip it and click **Enable/Disable Patches** to get Louder Pet Sounds, Fraternal Twins/Triplets and any of the December 30 additions you do not have yet. Tick Louder Pet Sounds if it is not ticked. Fraternal Twins/Triplets is off until you tick it or click Owner's Defaults. Your B222 saves stay where they are.

1. Unzip the whole `VF2-B222-Release.zip`, and keep its folders as they are.
2. **B222 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B222`, because Virtual Families 2 names its save folder after the executable. To bring your B221 families along, copy everything in `Documents\LDW\Virtual Families 2 - Modded B221` except the `Backups` folder into it. If B221 was using your own save folder, do the same inside that folder's `LDW` folder, then pick the same folder in B222's Save Folder window.
3. Open `Launch_GUI.bat`, pick the same settings as before, and click **Enable/Disable Patches**.

Coming from B220 or older? Read B221's release notes too: the patcher's files in the save folder got short names there.

## HD Graphics

The 2x and 4x art are both inside `VF2-B222-Release.zip`. There is no art to download or move. On the **Upscaling** tab, set **HD Graphics** to **2x HD Graphics** or **4x HD Graphics**. On the **Patches** tab, keep **Fix Vanilla Game Bugs** ticked.
