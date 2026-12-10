# VF2 B212 release notes

**This is a full release.** Everything below is proven by the build and the tests. **All of the live checks in a running game passed** (see "Checked in a running game"), but some of the newest changes have not been tried in a running game yet (see "Not yet tried in a running game"). Please try it on a copy of your families, and report anything that looks wrong.

**The patcher bundle.**
- For this update, the 32 executables are rebuilt from `main` at `958bcd2` (2026-12-10), with the newer Microsoft compiler (MSVC 14.52). The patcher finds its places in both these executables and the first B212 build's (#666).
- The companion DLLs are built, and the bundle is exported, from the same commit.
- The translation limits were made again from the new executables (in the notes pull request). B212 is a new version, not an in-place update of B211. It carries everything B211 had, plus the changes below.

All 32 executables are rebuilt. They gain:
- the Difficulty Sliders' eleventh number (Collectible Frequency);
- health 0 in Story / Cheat Upgrades;
- the Owned Upgrades window's host;
- Pick an Event and Content Filters building the game's event list first;
- the Set Age to 18 question;
- the More Events 2 money query;
- a Family History record for every cheat and value change made in the game (#625);
- exact pickups and All Children Collect Together (#627).

**B212 saves to its own folder**, `Documents\LDW\Virtual Families 2 - Modded B212`, because Virtual Families 2 names its save folder after the executable. See "Keeping your B211 families" below.

## Updated in place: what's new in this download

The B212 download has been replaced with a new build. It has everything B212 had, plus the changes in this section (#629 to #669). **B212 still saves to the same folder, so your B212 families stay where they are.** If you already patched with B212, download it again and patch once more.

### Upgrade Me! on the Details screen (#636, #647)

- **New row: Details Screen Upgrades**, on by default and ticked by Owner's Defaults, as in the Virtual Villagers patcher. It needs Fix Vanilla Game Bugs.
- The Details screen's **Upgrade Me!** button now opens an Upgrades window for the family member shown:

| Upgrade | Price | What it does |
| --- | --- | --- |
| Grant Youth | $50,000 | Up to 35 years younger, never under 5. If it would make a grown-up younger than 18, it asks first. |
| Grant Running | $40,000 | Gives the person the Running like (and takes away a Running dislike), so they run around. |
| Set Age to 18 | $50,000 | Sets the age to 18. |
| Change Appearance | $5,000 | Picks a new head and outfit, with live pictures. |
| Upgrade Me! (the store) | | The game's own Upgrade Me! page, as before. |

- Every price follows the Prices slider and the price cheats, and all four are free with Free and Guaranteed Cheats. Each one asks first, and you pay only on OK and only when something changes.
- **Change Appearance:**
  - Body and Head with < and >, live pictures from the game's own art in the chosen skin tone, and Random head, Random body or both.
  - **Head look: Auto, Young or Old.** Auto follows the age, as the game does (the older head from 45). Young or Old keeps that look at any age, in the house, on the Details screen and in events.
  - **Skin tone** and **Reset to birth tone**, **Gender presentation** and **Change sex...** (all free), **Undo changes** and **Reset to original**.
  - Nothing is changed while the window is open, so **Cancel puts everything back**.
- Every upgrade writes a Family History record.

### Choose Time Skip Amount (#651)

- **New button in the Time Controls window**, from the Virtual Villagers patcher: **Choose Time Skip Amount...** Type 1 to 72 years and press Start.
- The years pass as a run of Time Warps of up to 3 years each. Each next step waits until the game has run, unpaused, for about a second. So birthdays, leaving home and old age come by the game's own rules.
- It costs the store's Time Warp price ($2,000 by default; the price sliders and cheats count), paid once. It is free with Free and Guaranteed Cheats. Close, a bad number or too little money changes nothing.
- Loading a save or a new family stops the rest. When it's done, a message says how many years have passed.
- While a skip is under way, the Time Warp and Time Skip buttons say so instead of starting another.
- The Family History log gets a record when the skip starts, a Time Warp record for every step, and a record when it ends.

### Fixed: a second Time Warp press charged again (#653)

- Pressing **Time Warp** in Time Controls a second time, before the first warp had arrived, charged the price again but gave only one warp. Now the second press says "A time warp is already on its way" and charges nothing.

### Furniture Layering and Free Placement (#648)

Two new rows, **on by default** and ticked by Owner's Defaults and Select All. Both need Fix Vanilla Game Bugs.

**Furniture Layering:** show furniture above or below other furniture. Pick up or select a piece in the house, then press:

| Key | What it does |
| --- | --- |
| Page Up | In front of the next piece it overlaps |
| Page Down | Behind the next one |
| Home | In front of all of them |
| End | Behind all of them |
| Insert | Back to the game's own order |

- A hint in the game's own font shows the keys, and says what each press did.
- A piece keeps its layer when you move it.
- The layers are kept in a small file beside the save, which Copy, Move, Rename and Delete Player Slot and Back Up Saves carry with it. The save itself is not changed.

**Free Placement:** put furniture where the game normally won't let you, including over other furniture. It never lets a piece block a doorway or hallway, wall anyone in, cover the house's own fixtures, or sit where a family member needs to stand. The unpatched game still loads such a save with everything in place; it just won't let you put a piece down in such a spot again.

### Custom Events and Pick an Event, the Virtual Villagers way (#652)

- **Pick an Event** is now one window: the list on the left (type a letter to jump), the description on the right, with Pick This Event and Cancel. Cancel, Esc or the X gives the money back.
- **Write your own events in the game.** The Custom Events window lists the events from the patcher plus the ones you wrote, with a scrolling description. Use **Write a New Event...**, **Edit...**, **Delete**, **Play This Event** or **Cancel** (which gives the money back).
  - The writer has the title, the text, up to 4 answers, and the outcomes with their chances and effects. Every window has OK and Cancel.
  - Events you write are kept in the patcher's data folder, so patching again keeps them.
- **Story / Cheat Upgrades:** happiness and energy can be set to 0. Setting 0 asks first, and a warning line is shown.

### Added events: one popup, no white space, typo fixes (#632, #642)

- An event with only OK (for example Report Card Day) shows its result in the same popup, under its text.
- **The Family Trip** is one popup from the offer to the end.
- **No gap above an e-mail's "Subject:"**, and **no stretched spaces** between words.
- The popup is sized to its first page. A longer result scrolls in the same box, with the arrows and the mouse wheel.
- **The answers sit right under the text,** not at the bottom of the panel.
- A closing quote, period or "..." never starts a line on its own.
- **33 lines fixed:** results that started with a small letter, a double space, "on the wave pool" (now "in the wave pool"), and 17 British spellings made American.

### Last Names (#631, #633)

- **The Last Names window lists everyone the family tree knows,** living and dead, with their generation.
- **Autofill:** set one last name, and the person's descendants fill in by your rules. A name you typed yourself is never written over.
- **Random last names...**, as in the Virtual Villagers patcher: for those missing a last name or for everyone; one name per person or one per family; a Seed box and Reroll. If an earlier record already gave someone a last name, it asks first.
- **By generation:** pick a generation from 1 to 30, and set its last name for everyone or for each person.
- A spouse who marries in, or a founder, gets a last name the family hasn't used yet, while any are left.
- **The visiting Maid and Gardener get a random last name** (#633). Each keeps the same one on every visit, the save stays the game's own, and the first time is written to the Family History log.
- **Fixed: a parent's own last-name rule is kept after a new outfit or hairstyle.** Before, the baby could take the father's name even when the parent's own rule said otherwise.
- **Fixed: Repair kept finding "Give last names to everyone in the family tree"** after repairing. An heir's two Family Tree entries are now both renamed.

### Skin Tones

- **Random new people get a random tone the moment they're made** (#643). This covers the Adoption Certificate candidate and Try Again, a marriage proposal's suitor and Reject, the adoption events, Adoption Services (also when bought from the cheat menu or Special Upgrades), and the visiting Maid, Gardener and other workers (a new tone each visit). With a Preferred skin tone set, about 4 in 5 get it.
  - **Fixed:** adoption and proposal candidates were never toned before, so their pictures showed the game's own skin.
  - A revived person keeps their own tone.
- **Twins and triplets** (#643). The Skin Tones Settings window has three new sliders, 0 to 100: **Same tone**, **Each inherits from the parents** and **Each random**. Each multiple birth rolls one of them, by the sliders' shares. Default Patches: 100 / 0 / 0 (always the same tone). Owner's Defaults: 100 / 100 / 100 (an equal chance of each). The Conception and Birth records name the outcome.
- **By generation** (#650). The Skin Tones window gets a By generation section: pick a generation from 1 to 30, then set one tone for everyone in it (or Random), or each person's own. It covers everyone in that generation, the dead too, even people who had no tone kept yet. Their children and grandchildren follow by the inheritance rule, and tones you set by hand are never changed. Anyone who can't be matched safely is grayed out with the reason.
- **Family Tree portraits show each person's skin tone** (#649), in the tree window, the info tab, Export and Open in Browser. The hover text names the tone.

### Names on screen (#635)

- **The whole name on the Details screen.** A long name is no longer cut with "...". It is drawn whole and may run past the box.
- **Family Tree screen in the game:** the last name goes on a second line under the first name. Hyphenated and multi-word last names stay together.
- **Fixed: the Pause Game boxes in the game's Settings were blank at a Time Controls speed.** They now show No (not paused), and No keeps your Time Controls speed.

### Picture Studio: every pose, always (#629)

- Both tabs now offer 7 views, including two new ones: **the main screen's portrait** and **the Family Tree, as a child**.
- **From my save** offers all 7 for everyone, at home, left home or died. A view the game never draws that person in is marked, and the preview says what it is drawn from. It is never swapped for another view.
- Every grayed-out choice is named, with a short reason.

### Family Tree catches up with the Virtual Villagers tree (#645, #646)

- **No more blank pages** when generation numbers jump.
- **Children follow a moved parent:** moving someone to another generation takes their children, babies on the way and grandchildren with them.
- Lists and pages scroll sideways (Shift + mouse wheel, and a scroll bar).
- **The footer is never cut off** on a narrow tree; it wraps instead. Family lines no longer cross the subtitle, and a long title no longer runs into the Other Members heading.
- Everything the tree shows is in American spelling (color, center, favorite). Saved trees open as before.

### Repair Saves & Logs (#639, #644, #645)

- **The checklist always opens,** even when there is nothing to repair. A row with nothing to do is grayed out and says why.
- Long lists show 8 lines, then **Show the list...** for the rest.
- New **Backups...** and **Game speed...** rows open those windows for this family.
- **Missing Death records:** someone the save shows as dead, with no Death record in the log, gets one, marked as recorded afterwards.
- **Missing Revive records** are added for this family.
- **Renamed records** are added for renames that the previous save and your backups prove. Nothing is guessed.
- **Choose...** on the "Give last names" row opens the Last Names window for this family.

### Game Speed: backups (#637)

- **Set the speed in a backup...**: pick a backup, a save in it, and Paused or Normal. Only that backup's copy changes.
- **Pause older backups' saves:** backups made before the patcher paused its backups can be set to Paused, so a restored backup never catches up.
- Setting Normal now warns that the game will catch up the time from now until you next play.

### Game Mechanics: live countdowns (#640)

- On the Family members page, a running sickness or food effect shows a live countdown after its end time.
- New **Refresh** button, and **Auto-refresh** every 30 seconds (off by default).
- A line under the family says when the save was last written, and says in red when the game is running.
- **Browse...** picks the game's program for the running check. The window never writes a save.

### Small window fixes (#638)

- Every list in the Tools windows has scroll bars when it needs them.
- New **Backups...** button on the Tools tab.
- The Backups window shows **Real hours played**: the real time since the family began.

### Defaults match the Virtual Villagers patcher's (#641)

- **Revive is now off by default.** Owner's Defaults and Select All turn it on.
- **Select All Patches now leaves off** Skin Tones, Change Sex and Gender Presentation, Content Notes and Content Filters. It now ticks Learning Skills Never Fails, Sickness Speed and Food Eaten (their numbers stay as they are).

### Behind the scenes (#630)

- The Virtual Villagers patcher's skin-mask checking tools were added to the project, so both patchers check the masks the same way. This changes nothing in the game.

### Skin Tones: facial features visible on every tone, foreheads toned up to the hair (#634)

- Mouths and eyes no longer fade on Porcelain or any other tone: shadows keep the art's full shading, as in the Virtual Villagers patcher.
- Foreheads are toned all the way up to the hair, including the hairline's blend into the hair, so no light patches are left at the hairline, on the Family Tree portraits too. Hair is never toned, and eye whites stay untoned.

### Every picture of a person shows their skin tone (#655, #660)

- **Babies show their own tone** (#655): newborns, held babies, twins and triplets, in the game and in Picture Studio. A baby whose tone is Default/Base Game keeps the game's own look, as the owner asked: "babies born with the default tone should have the default tone as babies. everyone gets whatever skin tone they're set to".
- **Change Appearance: the four Holiday outfits** used to show the game's own skin for everyone. They now show the person's tone (#660).
- **Picture Studio's "Save all in this group"** used to give everyone the tone of the person you had picked. Now each person, and each baby they hold, keeps their own tone (#660).
- Every other place a person is drawn was traced in the game's own code and checked: the house, held babies, the Details screen, adoption, marriage proposals, event pictures and visitors, the Family Tree and Holiday outfits. All of them show each person's tone, and Default people keep the game's own look. The game never draws a child's parents on the Details screen.

### No jumbled buttons (#651, #658)

The owner asked: "Make sure the buttons arent jumbled!!". Every in-game dialog, the store rows and every patcher window was checked at 100%, 125% and 150% Windows scaling, in English and French.

- **Choose Time Skip Amount** has a Cancel button beside Start (#651).
- **Patcher windows size to their content** (#658): the main window's tabs, Enable/Disable complete, Translations and its editor, Picture Studio, Game Text, Unicode Font and Game Mechanics. On a small screen, a window scrolls instead of squeezing or hiding anything. Long path links and the header text wrap.

### Virtual Families 2's own icon (#656)

Every patcher window, the taskbar button, the heading and the check prompt after the game closes now show Virtual Families 2's own icon, taken from the game. Before, they showed a family emoji or a plain feather.

### Picture tab: the AI 4K Filter with a Strength slider and a live preview (#654, #659, #664)

- **New Picture tab.** Choose the **AI 4K Filter** or **Pixel-Sharp** (each game pixel a crisp square, with only the seams softened), and black bars or stretch.
- **Strength slider**, 0 to 100 in steps of 5. Its label reads "Strength: lower keeps the original pixel art; higher is smoother (more AI look)". 0 is Pixel-Sharp, 100 is the full AI 4K Filter, and **50 is the default**.
- **Live preview.** Under the slider, a picture of Virtual Families 2's Details screen with a family member shows the chosen style and Strength as you change them. It is drawn from your own game folder's pictures; no game art ships with the patcher.
- **Defaults.** Default Patches leaves the filter off (#654). Owner's Defaults turns it **on, AI 4K Filter at Strength 50, with black bars** (the owner: "turn it on at 50% strength in owners defaults"). Big Game Window stays on in both.
- The filter comes from the picture kit shared by all the LDW patchers (kit version 7), so every patcher's filter looks the same.

### Skin Tones: the forehead between the bangs (#665)

- Skin showing between the bangs is now toned, including its lit highlights. Before, a peach strip or light patches stayed on dark tones.
- Brows are only the thin drawn line over each eye; the shadow under the bangs is toned.
- Lavender, gray and white hair stay hair. A silver headband is never toned.
- The glasses woman's eyes are found again.

### A bigger patcher icon (#661, #662)

The game's own 64 px icon now sits beside the patcher's title, at its own size (the owner: "I would like the patcher icons to be big").

### Behind the scenes (#657, #663, #666)

- The README states the right settings count.
- The tests for the island-events helper now work with the newer Microsoft compiler. The helper's code was checked to read the same values as before.
- **The translation limits reader** no longer reads a bogus text id from inside the game's own text-manager call (#663).
- **Newer Microsoft compiler** (#666). Visual Studio updated itself to MSVC 14.52, which compiles three places in the game a little differently. Family History (and so Revive) and the Holiday outfits' skin tones now find their places in executables built by either compiler. This was proven on all 32 executables of both B212 builds, B211, B209 and the B200/B201 cores.

### Checked against the Virtual Villagers patcher: purchases, event popups and Custom Events (#667, #669)

VF2's events, purchases and Custom Events were checked line by line against the Virtual Villagers patcher, and every bug found was fixed. Where VF2 deliberately does something differently (for example, giving the money back when a paid event can't happen), it was left as it is.

- **Every purchase that doesn't happen is logged** (#667). The Family History log now records a purchase that was **cancelled** (Cancel, Esc, the window's X, No), **refused** (not enough money, nobody to choose, no room, no change needed, the game is busy or paused) or **refunded** (a picked event that can't happen when it is due or when its e-mail is read). This covers Pick an Event, Custom Events, Revive, Story rows, Time Warp, Choose Time Skip Amount and the Details screen's upgrades, as in the Virtual Families 1 patcher.
- **Re-patching keeps your paid picks** (#667). Patching the same folder again used to delete `Pending Events.dat`, losing every picked event that was paid for and still waiting. It is now kept.
- **Long runs of punctuation wrap** (#669) inside the event popup, instead of running past its edge. No text is dropped.
- **Four very tall answers** (#669): when the answers can't fit on the screen, they move into the scrolling text as "A: ...", "B: ...", and the buttons show only the letters. Every word is still shown.
- **Closing the game during a question answers nothing** (#669). Before, it applied the first answer's effects. An unanswered trip is not paid for.
- **A page with no choices says "(no effect)"** in its popup too, not only in the log (#669).
- **Write an Event refuses letters the game can't draw** when the Unicode text patch is off, and says why (#669). Accents, dashes, curly quotes and the euro sign still save.
- **A damaged `Written Events.dat` is never written over** (#669). It is kept as `Written Events.dat.damaged` (then `.damaged2`, and so on), and the original stays in place until the new file has been saved. A file that can't be checked is never treated as new.
- **The values in the Custom Events file are checked again when it is read** (#669), with the same rules as the editor. An event that can lower health or set food to 0 always asks "at your own risk".

### Not yet seen in a running game

These are proven by the tests (most of them run the real game code in an emulator), but have not been tried in the game yet:

- Babies' own tones and the Holiday outfit and Save all tone fixes (#655, #660); the window layouts (#658); the game's own icon (#656).
- Choose Time Skip Amount (#651), including its store-screen check.
- The second Time Warp press charging nothing (#653).
- Upgrade Me! on the Details screen, Change Appearance and Head look (#636, #647).
- Furniture Layering and Free Placement (#648).
- The Pick an Event window and the in-game Custom Events writer (#652).
- The added events' popup layout (#632, #642).
- Skin Tones: random new people, twins, By generation, features, hairline and forehead (#634, #643, #650, #665).
- The Maid's and Gardener's last names, and the last-name rule after a new look (#631, #633).
- Whole names, the two-line Family Tree names and the Pause Game boxes (#635).
- The Picture tab's Strength in the running game (#659). The DLL is proven in an emulator to draw Strength 0, 50 and 100 correctly.
- The new purchase log lines, the popup wrapping and tall-answer layout, the unanswered question, and the Custom Events checks (#667, #669).

The owner chose to release this update without a further in-game check.

## New

- **Scrollable Item Slots (like the Decorate tab)** (#594). This is a new row, on by default and ticked by Owner's Defaults. It needs Fix Vanilla Game Bugs.
  - The tool tray keeps its 2 tools. Its 7 item places become a window onto a list of **512** places, the same size as the Decorate tab's storage.
  - To scroll it, drag from an empty place or turn the mouse wheel over the tray.
  - The store's "Tray is full" only shows when all 512 places are used. A new item goes into the first free place, and the tray scrolls to show it.
  - Your save is not changed, so it still loads in the unpatched game, which shows the 7 items in view. The items out of sight are kept in a file beside the save.
- **Add the Red Ball** (#591). This is a new row, on by default and ticked by Owner's Defaults. It needs Fix Vanilla Game Bugs.
  - Virtual Families 1's red Ball ($10, never used up) is back as the first row of the Flea Market, with or without All 36 Flea Market goods.
  - The game still had all of the Ball's code and pictures; only the store row was missing.
- **Owned Upgrades...** (#586). This is a new button on the Story / Cheat Upgrades page.
  - It has 18 tick boxes: the 10 Home Renovations, Anti-spam Software, the Rockhound Certificate, the On Call Maid, the Gardening Service, the Brokerage Account, the Food Club, the Health Plan and the Lucky Rock.
  - A ticked box means the family owns that upgrade.
  - **Apply** lists every change and asks Yes or No first. No changes nothing.
  - Turning an upgrade on is free.
- **Check Saves & Logs...** and **Repair Saves & Logs...** on the Tools tab (#590), the same as in the Virtual Villagers and Virtual Families 1 patchers.
  - **Check** marks each of one family's files OK, WRONG, NOTE or UNCHECKED: the save and its previous save, the slot name, the Family History log, the Names and Last Names files, Up to 28 Children, outfit pictures, Revive, Skin Tones, Family Statistics and `ldwLog.txt`. It only reads.
  - **Repair** offers only safe fixes. It backs up first and refuses while the game is running.
  - **Check logs automatically** (on by default) checks each saved family after the game closes, and asks **Repair** or **Not now** only when something can be put right.
- **Full Names on the Details Screen** (#597, #599). This is a new row, on by default. It needs Fix Vanilla Game Bugs.
  - Opening a family member's Details screen no longer cuts a long name to 18 letters.
  - The name box is wider. A name that still doesn't fit shows its start followed by "...".
- **Backups: Details...** (#596). Restore Saves and Back Up Saves' results get a Details... view of each backup: names, family members, generation, money, food, game speed, dates and the patcher logs kept. It only reads.
- **Search patch names:** (#598). A box above the patch list shows only the patches whose names contain what you type.
  - Patch Selection Settings' search now works the same way: it matches the typed text as one piece, not the words in any order.
- **Game Mechanics: food needed** (#587). The Family members page shows the food the family needs over 8 and 24 hours of real time so that no meal is missed, counting everyone at home and every baby on the way, and compares it with the food in the house.
- **Story / Cheat Upgrades: health 0** (#584). Health can be set from 0 to 100. Setting it to 0 first asks Yes or No (No is the default), because the family member may die or the game may act unpredictably.
- **More Events 2** (#582, #603, #607). 27 more family moments, plus three events put together fresh each time: **The Family Trip** ($100 to $500, only places you can afford), **Milestone** and **Good News From School / Work**. More Events then has 70 events.
  - Lines that need an age now have one: nobody does or says what their age doesn't normally let them (#603).
  - An event needs what its words take for granted: a spouse, a child at home, a job or the money (#607).
- **Change Sex, Gender Presentation and Original Looks** (#592). A new "Looks" group on the Story / Cheat Upgrades page, with **Change sex...**, **Gender presentation: use the other sex's look** and **Reset to original**.
  - **Change Sex and Gender Presentation** is a new row, off by default. Owner's Defaults and Select All tick it.
  - **Original Looks** is a new row, on by default.

## Difficulty Sliders: eleven, and the presets are final

- **Event and Collectible Frequency are now two sliders** (#583):
  - **0.1-10x Event Frequency** sets how often Random Events come, e-mail and pop-up. Owner's Defaults sets it to **4x**.
  - **0.1-10x Collectible Frequency** sets how often collectibles appear. Owner's Defaults sets it to **1x**.
  - If you used the old combined slider, your number carries over to both.
- **The Easy / Normal / Hard numbers are approved** (#581). They are unchanged from B211, with both frequency sliders at 1x in all three.

## Skin Tones

Skin Tones now matches the Virtual Villagers patcher (#593, #595, #600, #601).

- **Eleven tones.** The game's own skin, **Default/Base Game**, is first on the scale, followed by Porcelain through Ebony.
- **Babies:** 95% get a tone close to their parents' average, and 5% get any of the eleven. Twins and triplets match.
- **People who arrive** get any of the eleven tones. With a Preferred skin tone set, 80% of them get that tone.
- **Chance of random skin tone** (1 to 100) is new in the Settings... window.
- **Porcelain** has soft pink shadows.
- **Ebony** no longer turns too light on its lit side (the owner chose "B: medium cap").
- **The masks** were fixed from the owner's descriptions of every outfit and head. Eyebrows, lips, eye color and eye whites keep their colors, clothes are never toned, and hands, arms, legs and feet are toned all the way.
- A **Birth** record names the baby's tone, and **Reset to birth tone** writes an "Appearance changed" record.
- Every tone change is free.
- The Skin Tones row starts with the red IMPORTANT line.
- Owner's Defaults turns Chance of random skin tone on at **50**: half the babies get a random tone and half take theirs from their parents, as in Virtual Families 1 (#601). Default Patches leaves it off.
- **A face is now the same tone as the body** (#624). Before, a face could come out a little lighter than the neck, arms and legs (the owner saw it on Rosella Fischer's portrait), because the shading was worked out for a whole row of pictures at once, and some rows hold two people. Now each person is shaded once, from their own skin, for all of their pictures.
  - So a color is toned the same in every frame of a person, and nothing flickers or shimmers while they walk or turn.
  - Only the shading changed. The masks (where skin is) are the same.
- **Gray eye whites and gray irises stay untoned** (#622, merged f1c929c). This was a release blocker: on women 35 and 36 (`female_heads00` rows 35 and 36, front views), the gray eye whites and one gray iris were still toned, and the owner's rule is that eyes keep their own color.
  - The mask tool now finds a gray eye from the anatomy, not from color alone: a round pupil (at most 4 px each way), at least 3 hueless whites right beside it inside a white of at least 8 px, and a ring that is mostly darker than the lit face around it.
  - What stays untoned for such an eye: its gray iris, and every near-white or hueless gray pixel joined to it within 6 px. Every eye also keeps the hueless gray part of its white that is darker than the lit face (three-quarter views).
  - Toned eye-white pixels are 0 on every head sheet. The same gray-white sockets on other heads in both heads sets are untoned too. Pixels no longer toned: `female_heads00` 2,044, `female_heads10` 2,075, `male_heads00` 2,701, `male_heads10` 3,699, `bigheads00` 820, `bigheads10` 1,091.
  - These stay toned, each checked on real art: pale cheeks, the shine on the bridge of the nose, a cream scalp next to a mohawk, glints on glasses, hair strands over a forehead and a pale forehead jewel.
  - Every body sheet and the carrying sheet are unchanged.
  - A new test covers a wide gray-white eye with a gray iris and a pale cheek under it.

## Changed

- **Every patch with a Settings... button** starts its description with a red, bold line: "IMPORTANT: Before patching, please check Settings beside this patch's name to ..." (#588).
- **The patch list has no length limit** (#589). The mouse wheel works anywhere on a row, and the keyboard scrolls the list once it has focus.
- **The Bank Interest Rate Settings window** no longer says the same thing twice (#580).
- **More Events: Fireflies** now counts as an insect event for the Content Filters (#581).
- **Family Tree** loads its pictures more reliably (#608).

## Fixed (from the live test of the Virtual Families 1 patcher)

- **Pick an Event** now offers the game's own events in a fresh session (#585). Before, the list was empty until the first Random Event had happened.
- **Content Filters** now always apply (#585). Before, they never applied when the session started before the game's event list existed.
- **Set Age to 18** (Details) now asks "Set {name}'s age to 18? This changes their age from {age} to 18." with Yes and No (#585).

## Fixed

- **R Refreshes the Store** could stay off in one of the 32 executables (#620). The patcher looks for the store in the game's memory, and in that one build it found a few menu words that happened to look like the store. It now checks that what it found really is the store. The same check now also guards the title box and Render Unicode with In-Game Fonts, which use the same search.

## Fix Vanilla Game Bugs: the e-mail hint

- **"Drag {him/her} to the computer to read message!"** (#623). In the unpatched game, clicking the envelope at the top right while an e-mail waits showed this hint with its braces. With Fix Vanilla Game Bugs (on by default) it now names the person: "Drag her to the computer..." or "Drag him to the computer...", for the family member you had selected, or else the one at home. With several at home and none selected, it says "him/her" without the braces. A translation's own he/she words are filled the same way.
  - Virtual Families 1 had the same bug, fixed in its Fun Patcher (#165).
  - It is a small new DLL. The game file, your saves and the game's data are not changed.

## Island events in the game, and more (#610 to #617)

- **Island events show in the game itself, like Virtual Villagers** (#611). More Events (with its three mixers), Custom Events and Pick an Event no longer open a Windows window. They now use the game's own event popup, in the game's own fonts.
  - An e-mail event is a real e-mail: the envelope shows on the computer, and you see the event when you drop a family member on the computer to read it.
  - A popup event waits until the cheat menu or the store is closed, then shows in the game's popup.
  - These stay Windows windows, because the rule is for island events only:
    - cheat menus and Yes/No questions;
    - the Story / Cheat Upgrades messages;
    - the Time windows;
    - the Custom Events chooser list;
    - the patcher itself.
  - Each event has up to 4 answers. Long text is never cut: it wraps, and the page scrolls.
  - The three event patches now need **Render Unicode with In-Game Fonts**, for any letter the game's fonts lack. Ticking one of them ticks it, and Use Unicode Font cannot be on with them.
- **Every outcome lists what it did** (#615).
  - Under the result there is one line per effect, with the real number drawn (for example, the money gained or lost), as in Virtual Villagers.
  - An outcome that changes nothing says "(no effect)".
  - A line only shows when the effect reaches someone, and there is no line for a zero amount.
  - Every line can be translated.
- **Popups fit their text** (#617, from the #611 live check):
  - a long answer wraps inside a taller button, drawn with the game's own wide button picture;
  - the scroll arrows show only when the text is longer than its box;
  - "Pick This Event" fits inside its green button;
  - the text is white on popup events and the game's brown on e-mail events, as the game does it.
- **More Events: a replacement chance slider** (#614). More Events' row has a new **Settings...** button with a slider from 0% to 100%, in steps of 5. It sets how often a natural Random Event is replaced by one of the added events.
  - It is **30% in Default Patches** and **50% in Owner's Defaults**.
  - Before, each event drew a chance between 30% and 50%.
  - Events you pick yourself (Pick an Event, Roll the Dice, Custom Events) never use the chance.
- **Faster event loading** (#616).
  - The More Events list and the Custom Events fingerprints are now made once, instead of on every check.
  - The Custom Events chooser fills its list in one draw.
  - No freeze-sized cost was found in VF2, so these are small speed-ups.
- **Skin Tones: masks checked on every head and body** (#613, from the owner's "Check all the heads and bodies for the release"):
  - faces are toned up to the hairline, and eye whites, brows and lips are never toned (toned eye-white pixels went from 2,335 to 0);
  - tan, golden and blond hair beside the face is no longer toned on the women and men who have it;
  - woman 37's bare lower legs are toned, and the tulips on her skirt are not;
  - the Holiday pajamas' snowflakes are not toned, and the bare feet are toned whole;
  - small specks on hems and prints are no longer toned.
- The grayish eye whites on `female_heads00` rows 35 and 36 are fixed in this build (#622; see Skin Tones).
- Test-only and release-prep changes:
  - #610: the Family History loader test answers 0 for Check logs automatically.
  - #612: the first B212 notes, config, identities and counts.

## Logging: everything is written to the Family History log (#625, #626)

The owner's rule (2026-12-06, every Virtual Villagers and Virtual Families game) is "everything is important and must be logged". Both pull requests are merged. #626 is the companion DLLs and #625 is the executable and the patcher's tools. If the Family History DLL is missing, nothing is written and nothing else changes. If a family has no log, none is started, and a log that cannot be written is left as it is while the change stands.

**From the game (the executable, #625, merged 39e4835):**
- **Cheat Upgrades rows and the store's Special Upgrades** write one **Cheat** record each, with the row's English store name, the family member on the Details screen (if any) and the change as old to new. This covers money, food, owned or not owned, on or off, the bank interest rate, collected items, store prices (what $100.00 costs, with every price cheat and the Prices slider), the sock pile, the armed pregnancy one-shots, and each family member at home whose bar changed or who was cured.
  - Nothing is written when nothing changed, when Force Marriage Email has no one to propose, or when a row stops early (No on Set Age to 18, a full like list).
  - Divorce Spouse has no Cheat record, because its own Divorce record already covers it. The renovation styles are a look you pick, not a cheat, so they write nothing.
- **Set Age to 18** writes one **Values changed** record: age in whole years, health, happiness, energy and fed, before and after.
- **Owned Upgrades** writes one Cheat record per upgrade changed (for example "Food Club: not owned -> owned"). While the Brokerage Account is bought again and again until it counts as owned, the store rows stay quiet.

**From the patcher's tools (#625):**
- **Last Names window:** one **Renamed** record per person renamed. It is part of the same all-or-nothing change, so a failure undoes it too.
- **Repair Saves & Logs:** one **Repaired** record per repair done. "Give last names to everyone in the family tree" writes one Renamed record per person. The age of someone who died reads "(unknown)".
- **Game Speed:** one **Game speed changed** record (old speed, new speed, the backup's name, the generation), as in Virtual Families 1.
- **Restore Saves:** one **Backup restored** record in each restored slot's log (what was restored, where the saves were before, the generation). A backup you just restored still reads as "already matches".
- **Not logged on purpose:** Delete Slot (it wipes by design). Copy, Move, Rename Family and Skin Tones already wrote records.
- The Family History document (`docs/FAMILY_HISTORY.md`) describes the new records.

**From the companion DLLs (#626, merged 64b9f73):**
- **Cheat Upgrades' "Set exact values"** writes one **Values changed** record with the values as the list shows them, before and after. It lists only the fields that changed, and nothing when none did.
- **Custom Events and More Events** log who the event was about, the choice made and every effect line, with "(no effect)" when there was none. A Custom Event record gives each page's own choice. The spouse and child-of lookups fall back to the log.
- **Time Warp** writes a record once the warp is paid: the age added, the cost or free, and the family members.
- **Change Sex and Gender Presentation:** turning the presentation on or off writes an "Appearance changed" record, only when it actually changed.
- **Skin tone lines** are added to Marriage, Arrived and New Generation records, and the Revived record names the skin tone given back.
- **Last names:** each Birth, Arrived, New Generation or Marriage record gets a "Last name from:" line, and the Last Names tool reports where each name came from. The pool of used names now includes every last name in the log.
- **The family rules** (the baby's father, last names and "child of") also read the Conception and Birth records in the log. A birth after a load finds the father in the mother's last Conception record when the Family Tree no longer has his looks, and when the Family Tree lookup fails the birth father falls back to the conception father.
- The Family History DLL has new exports for all of this, and log readers for the other companions.

**Deliberate gaps (not logged yet):**
- **Outfits:** the game's outfit code knows only the picture, not the person wearing it. Logging it needs a new pinned site in the executable.
- **Careers:** there is no pinned address or calling convention for the career change in the docs. Logging it needs a new executable pin as well.
- **Revive candidates from logged deaths:** a Death record does not hold the villager bytes a revival restores.

## Pickups (#627)

The owner asked for these two patches in every Virtual Villagers and Virtual Families game.

- **Exact pickups.** This is a Fix Vanilla Game Bugs fix, on by default.
  - The bug: when a family member picks up a collectible, the game removed the nearest collectible of the same kind, up to 1,000 pixels away, not only the one they were dropped on. In Virtual Families 2 that could remove a second copy that the neighbor-collectible event had put on the ground.
  - Now a pickup only reaches as far as the drop itself (30 pixels), so only the item they were dropped on is taken. A single pickup is unchanged.
- **All Children Collect Together.** This is a new patch, **off by default and on in Owner's Defaults**.
  - Drop one child on a collectible in the yard, and at that moment every other child at home also gets the item, one copy each. A child is anyone under 14 whom the player could drag right now (at home, alive, not already in the hand).
  - The first copy goes into the Collection; any copy the family already has is sold for the game's own price, and the Collection goals count every copy. Once the others have the first copy, the dropped child's own pickup is a duplicate and is sold.
  - Then the children all run over and bend down for it, for show only: they already have the item, so it still counts if the walk is interrupted. Nothing is carried or taken from the yard. Each item is handed out only once, so dropping another child on the same item gives no more copies.
  - Messes and fossils that need the Rockhound Certificate are left out. Dropping a grown-up on an item is unchanged.
  - Each such drop writes one "Collected Together" record to the Family History log, naming the item and who got it.

## Defaults

**Off by default:**
- Cheat Upgrades; Free and Guaranteed Cheats; All 36 Flea Market goods; All outfits and hairstyles always for sale;
- the transparent invisible-furniture swap; Up to 28 Children; Use Unicode Font;
- Skin Tones; Sharp Full Screen Picture (AI 4K Filter); Content Filters; Content Notes; More Events; Every Random Event Can Happen; Learning Skills Never Fails;
- the eleven Difficulty Sliders (at 1x and 10% they are the normal game);
- Change Sex and Gender Presentation; All Children Collect Together; Revive.

**On by default:** everything else, including the new Scrollable Item Slots, Add the Red Ball, Full Names on the Details Screen and Original Looks, and this update's Details Screen Upgrades, Furniture Layering and Free Placement. The bundle offers 81 settings: 53 on and 28 off.

**Owner's Defaults** ticks everything except Up to 28 Children, Use Unicode Font, Content Filters and Learning Skills Never Fails.
- Sharp Full Screen Picture (AI 4K Filter) is on at Strength 50 with black bars (#659), and Big Game Window is on.
- Each Difficulty Slider gets the owner's own number: Prices, Sickness and Food Eaten 2x; Salary 0.5x; Bank Interest Rate 1%; Event Frequency 4x; the rest 1x.
- More Events replaces **50%** of natural events.
- Skin Tones: no preferred tone, and Chance of random skin tone on at **50**.
- Render Unicode with In-Game Fonts is on, and Use Unicode Font is off.

**Default Patches** leaves More Events at 30% and Chance of random skin tone off. Cheat Upgrades, Free and Guaranteed Cheats, and Learning Skills Never Fails are all off. Original Looks and No AI Icons are on by default, but they sit under Cheat Upgrades, so they do nothing until it is ticked.

## Keeping your B211 families

Copy everything in `Documents\LDW\Virtual Families 2 - Modded B211` except the `Backups` folder into `Documents\LDW\Virtual Families 2 - Modded B212`. That includes the `Virtual Families 2 Patcher Data` and `Virtual Families 2 Patcher` folders (the new Item Slots files live in Patcher Data).

## Checked in a running game

**All of the live checks passed.** They included:

- **The e-mail drop onto the computer:** an e-mail event is read when you drop a family member on the computer. It plays once and does not play again.
- **The new e-mail hint** (#623): it names the person instead of showing "{him/her}".

## Not yet tried in a running game

- A face the same tone as the body (#624), and the gray eye white fix (#622).
- The logging additions (#625, #626).
- Exact pickups and All Children Collect Together (#627). Both are tested against the game's own code in an emulator, but neither has been seen in the running game yet.

(When first written, this section said: "Nothing in B212 has been checked in a running game yet. That is why it is a PREVIEW." The live checks above have since passed.)

## Checks

Checks for this update's build, run from main `958bcd2` on 2026-12-10:

- **Matrix and DLLs.** All 32 variants and every companion DLL were built fresh from `958bcd2` with MSVC 14.52. The translation limits were regenerated from the new executables, and are the same as committed.
- **Release gate: passed**, with no hard failures in the bundle checks (grep for debug code, test translations and developer-PC paths; imports; shipped defaults).
- **Full test suite** with the release-only tests: **5,718 passed**, 423 skipped, 9,595 subtests passed. The one failing file is `work/test_island_helper_compiled.py`'s identity check, which compares the new executables with identities committed before the export. The export then recorded them (#668).
- **The pin tests that skip in the release run**, run on their own with this build's executables: 230 passed and 13 skipped; Revive 410 passed.
- **Build-checkout tests** in a matrix worktree: 92 passed. **Bundle tests** against the zip: passed.
- **Settings:**
  - Owner's Defaults has only Content Filters, Learning Skills Never Fails, Up to 28 Children and Use Unicode Font off. Its Sharp Picture.ini holds `Style=ai-4k` and `Strength=50`, with black bars.
  - Default Patches has Sharp Full Screen Picture off.

The checks below were run on the first B212 build.

Run on the final build, from main `129dda2` (the merge of #627), on 2026-12-07.

- **Matrix and DLLs.**
  - All 32 variants are built from `129dda2`, in 8 parallel parts seeded from B211.
  - Every companion DLL is built fresh from `129dda2` with the regenerated translation limits. Their SHA-256 values are in `docs/b212-matrix-manifest.md`.
  - The identities are in `data/vf2/release-identities-B212.json`, made again by the export.
- **Translation limits** were made again from the new executables (`src/` and `work/vf2_translation_limits.json`, `b200tr_limits.h`). The patch strings did not change.
- **Release gate: RELEASE GATE PASSED.**
  - The variant identities authenticate.
  - The extracted payload passes every check.
  - The shipped defaults match the SETTINGS table.
  - No features are lost against 32 retained releases (B179 to B211).
- **Full test suite** with the release-only tests: 4,775 passed, 167 skipped, 9,522 subtests passed. Two files failed, and both were expected before the notes PR:
  - `test_island_helper_compiled` compares the executables with the committed identities. After the export made them again, it passes (8 passed).
  - `test_verify_offline_bundle_zip` ran before the B212 zip existed, so it checked the newest older zip. Against the B212 zip it passes.
- **The pin tests that skip in the release run**, run on their own with the build's executables: 211 passed and 13 skipped; Revive 406 passed.
- **Build-checkout tests** in a matrix worktree at `129dda2` (generated C++ compiles, transparent furniture drop, spa lounger, hammock, both Achiever tests): 92 passed.
- **Bundle tests** against the zip (`test_verify_offline_bundle_zip`, the README counts and the B180 GUI docs): 85 passed. The README now says 78 settings and 27 off by default.
- **Grep of the unzipped bundle (7,665 files):**
  - No test translation ships. The only match is the guard in `vf2_translation_format.py` that keeps test translations out.
  - No developer-PC paths.
  - No debug code in the patcher's Python. The only "TODO" lines are inside ICU's Thai word list.
  - `OutputDebugString` is imported by three DLLs (Custom Events, Story, Time) and by every executable, as in B211. No VF2 source calls it.
- **Imports:** every Python module of the unzipped bundle imports from the bundle itself (70 of 70).
- **Settings check** (`tools/vf2_owners_defaults_dump.py`). It presses Owner's Defaults in the bundle's patcher and in the repository's GUI, presses Default Patches, and applies each result to a copy of the game.
  - The two Owner's Defaults results are the same.
  - **Owner's Defaults:** only Content Filters, Learning Skills Never Fails, Up to 28 Children and Use Unicode Font are off (All Children Collect Together is on). More Events replaces 50%. Skin Tones has no preference, random 50. Render Unicode with In-Game Fonts is on. The sliders are 2, 2, 2, 1, 0.5, 1, 1, 1, 1, 4, 1.
  - **Default Patches:** Cheat Upgrades, Free and Guaranteed Cheats, Learning Skills Never Fails and All Children Collect Together are off. More Events is off (30%). Every slider is at 1x (and 10%).

## Download

- File: `VF2-B212-Release.zip`
- Size: 175,336,691 bytes
- SHA-256: ee933d4a449f61104f7190fb2a6bea0663ba632cde57ce160853c929d4e54c83
- Built from commit 958bcd2

SHA-256 of VF2-B212-Release.zip: ee933d4a449f61104f7190fb2a6bea0663ba632cde57ce160853c929d4e54c83
