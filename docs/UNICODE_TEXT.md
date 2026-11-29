# Unicode text: one limit for every name box (2026-11-02, 1,200 bytes from B208)

The Unicode text settings themselves (Render Unicode with In-Game Fonts, Use Unicode Font) are described in the
README ("Render Unicode with In-Game Fonts") and `runtime/b200_unicode_sites.py`. This file is the part both
settings share with Virtual Families 1's `docs/UNICODE_TEXT.md` (Virtual-Families-1-Fun-Patcher PR #61): names up
to 1,200 bytes (the owner's decision of 2026-11-03, "All games: up to 1,200"; B207 had a 300-character cap).

## One limit for every name box

### Release note

> **Long names, everywhere.** With Render Unicode with In-Game Fonts or Use Unicode Font on, every name box takes
> names up to 1,200 bytes (up to 1,200 plain letters; fewer when letters need more bytes): the slot menu's family
> names and New Player, the new family's name, a family member's name, adoption and dating; Rename Family and Copy
> Player Slot take the same. It is one limit,
> shared with the other Fun Patchers. Characters are counted as you see them (a letter with its accents, an emoji
> with its skin tone or a family emoji is one), and Backspace removes one whole character. A long name scrolls in
> its box while you type it. The save itself is not changed: a name that fits its field is kept there exactly as
> before; a longer one is kept there as its short form (its start and "...", or "2...", "3..." when two would
> start alike) and the whole name is kept beside the save, in `Virtual Families 2 Patcher Data\Names`. The game
> shows the whole name wherever it shows that name, fitted with an ellipsis (…) only where the game leaves room
> for a name's usual length; the Family Tree Maker, the Family History reader, Rename Family and Copy Player Slot
> use the whole name. Back Up Saves, Restore Saves and Copy Player Slot carry the Names files with the saves. With
> both settings off the game still loads and plays such a save and shows the short form.

### The limit and why (VERIFIED in the exe)

`NAME_BOX_BYTES = TEXT_BOX_CEILING_BYTES = 1,200` in `src/vf2_game_text.py` is the only place the number is
written; there is no separate character cap (B207's `NAME_LETTERS = 300` is gone), and the mark `NAME_MARK = "..."`
sits beside it. `runtime/tools/gen_b200_name_limit.py` writes the DLLs' copy, `kNameBoxBytes` in
`runtime/native/b200unicode/b200name_limit.h`, from it; `tests/test_name_limit.py` checks that the committed header
is exactly what the generator writes and that no other module defines the limit or a character cap. The counter in
Rename Family and Copy Player Slot reads "N / 1200 bytes (K characters)".

The ceiling is the LDW engine's own: `ldwTextControl::SetCanEdit` clamps every box's limit to `0x4B0` = 1,200 bytes
(`mov edx, 4B0h` / `cmp [ebp+0Ch], edx` / `cmovl`, at +45h..+50h of the function) and allocates limit + 1 bytes;
Virtual Families 1 and Fish / Plant Tycoon have the same cap. A box takes a typed code point only while the text
stays within 1,200 bytes as stored: 1,200 one-byte characters (ASCII and Windows-1252 letters), 600 of two bytes,
300 of four (Cuneiform) and so on, cut at whole characters (a joined family emoji is 25 bytes). The cap is not
patched past.

### The boxes (all ten SetCanEdit calls that make a name box; VERIFIED)

Found in the live executable by whole-function pins (`runtime/b200_unicode_sites.NAME_FUNCTIONS`; the B200
executable is relocated and each matrix variant links differently, so the DLL holds no address). The generator
`runtime/tools/gen_b200_unicode_sites.py` proved all ten in the core executable and every one of the 31 other
B200 matrix executables.

| SetCanEdit call (function, kind) | Stock limit | The box | Where its text goes (GetText -> copy) |
| --- | --- | --- | --- |
| `theChangePlayerDlg::theChangePlayerDlg` x5, F | 14h | the slot menu's five family names | `GetText(gs+25B30h + 15h x (k-1), 14h)` straight into the slot's 21-byte field |
| `theChangePlayerDlg::HandleMessage`, F | 14h | New Player | the same five reads; `GetText(local[20], 14h)` compared with "New Player" |
| `theCreateNickNameDlg::theCreateNickNameDlg`, F | 14h | the new family's name | `GetText(gs+25ABCh, 14h)` straight into the 20-byte field |
| `theVillagerScene::theVillagerScene`, M | 12h | renaming a family member | `GetText(local[20], 13h)`, `CFamilyTree::ChangeName`, `strncpy(member+6A64h, local, 19h)` (Done and UpdateSelection) |
| `CAdoptionScene::CAdoptionScene`, M | 12h | adoption | `GetText(local[20], 13h)`, `strncpy(member+6A64h, local, 19h)` |
| `CDatingScene::CDatingScene`, M | 12h | dating: the partner's name | `GetText(local[20], 13h)`, `strncpy(member+6A64h, local, 19h)` |

F: a family name, 19 bytes in the save; M: a family member's name, 18 bytes as typed (the field is 25 bytes, the
stock box keeps 18).

Not names, left at their stock limits: `RedeemCreditDlg` (a 20-byte code), `CFamilyTreeInfoDlg` (the Family Tree
note, 80 bytes) and `theAlignVillagerScene` (the developers' animation tool, 20 and 31 bytes).

### The copy-site audit (every GetText call; VERIFIED)

The enlarged buffer is the box's own (`impl+30h`, allocated by SetCanEdit / SetText with limit + 1 bytes). Every
copy of a box's text into a fixed buffer goes through `ldwTextControl::GetText(buffer, size)`, which the DLL
replaces: it writes exactly `size` bytes (the text cut to at most `size - 1` bytes at a character, then zeros), and
a name box gives the game only the short form, never more than the stock game could store.

| GetText call | Size | Destination (fixed buffer) | Then | Result at 1,200 characters / 1,200 bytes (emulated) |
| --- | --- | --- | --- | --- |
| `theVillagerScene::HandleMessage` (Done) | 13h | local[20] at ebp-18h | ChangeName(member, local); `strncpy(member+6A64h, local, 19h)` into the 25-byte field | short form (<= 18 bytes); no byte outside the local's 19 or the field's 25 changes |
| `theVillagerScene::UpdateSelection` | 13h | local[20] at ebp-18h | the same | the same |
| `CAdoptionScene::HandleMessage` | 13h | local[20] at ebp-18h | `strncpy(member+6A64h, local, 19h)` | the same |
| `CDatingScene::HandleMessage` | 13h | local[20] at ebp-18h | `strncpy(partner+6A64h, local, 19h)` | the same |
| `theCreateNickNameDlg::HandleMessage` | 14h | gs+25ABCh (20 bytes) | none (written in place) | short form (<= 19 bytes); nothing outside the 20 bytes changes |
| `theChangePlayerDlg::HandleMessage` x5 | 14h | gs+25B30h + 15h x (k-1) (21-byte fields) | none | short form; nothing outside the 20 bytes changes |
| `theChangePlayerDlg::HandleMessage` | 14h | local[20] at ebp-24h | compared with "New Player" | short form; nothing outside the 20 bytes changes; nothing recorded |
| `RedeemCreditDlg::GetName` | 14h | this+64h | not a name box: its stock limit 14h, GetText cuts to 19 bytes | unchanged behaviour |
| `CFamilyTreeInfoDlg::HandleMessage` | 50h | record+86h | not a name box (stock limit 50h) | unchanged behaviour |
| `theAlignVillagerScene::HandleMessage` | 1Fh | an animation record | not a name box | unchanged behaviour |
| `CDayNightCycleTestDlg::HandleMessage` | 64h | local[100] | not a name box (no SetCanEdit) | unchanged behaviour |

The box buffer's pointer itself is read only by the box's own methods (SetCanEdit, SetText, its Draw and
auto-size, HandleKey, GetTextLength, GetText and the destructor); the DLL's Draw hook (below) keeps the stock draw
from cutting it.

### How it works (`runtime/native/b200unicode/b200names.inc`, in vf2unicode_b200.dll and vf2unicodefont_b200.dll)

Two more function-entry hooks, a separate group: when any of its nine pins is not found exactly once, the DLL
installs the Unicode text without the long names (`B200Unicode_Status.names = 0`), never nothing at all.

| Site | What the DLL does there |
| --- | --- |
| `ldwTextControl::SetCanEdit` | called from one of the ten name-box calls (its return address): the limit is 1,200 bytes; a box given a short form opens with the whole name |
| `ldwTextControlImpl::Draw` | the stock draw deletes bytes from the end of the box's own text until it fits; a name box too long for its width draws a copy instead -- the end that fits while it is typed into, its start with "…" otherwise -- so its text is never cut |

and the first part's hooks do more: HandleKey stops a name box at its bytes (1,200, no character cap),
and lets a name box scroll instead of refusing a character wider than the box; SetText opens a short form as the
whole name; GetText of a name box gives the short form (`ShortFor`, the rule of `vf2_names.short_form`; the
short form the box opened with only while its text is still that whole name, so a changed name with the same
start gets one of its own: `test_a_renamed_name_with_the_same_start_gets_its_own_short_form`) and
records the whole name in the Names file of the slot the destination belongs to (the slot menu's field k: slot k;
the new family's name and a member's name: the slot being played, gs+25B20h; a local the game only compares:
nothing); DrawString and GetWidth draw and measure the whole name wherever a short form is drawn, fitted with "…"
into the width of as many "W" as the field holds bytes (the widest name the stock game can show there);
DrawStringJustified (dialogs, events) gets each whole name fitted into its short form's own width, so the stock
wrapping and the heights the game measured from the stored text still hold. Every short form ends with "...", so
only text with "..." in it is looked at.

**The short form** (`src/vf2_names.short_form`, the same in the DLL): a short form already standing for this name
is used again; a name that fits and is no other name's short form is stored as it is; else the longest start that
fits with the mark (trailing spaces dropped) + "...", then + "2...", "3..." until it stands for no other name in
any slot (a family name's short form shows in the slot menu beside the others). It is unique, so it names one
family member: it follows them wherever the game copies their name (their children's parents' names, the Family
Tree's records, their death), through Copy Player Slot, Back Up / Restore Saves and a rename. A typed name the game
set into a box (SetText) and the player did not change is given back unchanged: the stock rule of
`tests/test_name_boxes.py` (a name too long for its box is never cut by viewing it) still holds.

**The Names file**: `<saves>\Virtual Families 2 Patcher Data\Names\Virtual Families 2<N>.ldw.txt` (the save file's
name + ".txt", from the game's own MakeGameStatePath), UTF-8 lines `VF2 Names 2`, then
`short<TAB>room<TAB>whole name<TAB>CRC` (room: the field's bytes it was made for; CRC: the CRC-32 (zlib) of every
byte of the line before its last tab, 8 upper-case hex digits). A line whose CRC does not match, or that is cut short
or merged with another, is skipped; B207's `VF2 Names 1` (three columns, no CRC) is still read, and the next name
written makes the file version 2. Written through a temporary file and MoveFileEx, at once when a name leaves its
box; a record that could not be written, or that was made while no save slot was known, stays pending and is tried
again at a later draw (at most every 2 seconds; a record with no slot goes to the slot being played once there is
one), and at once after every save of the game (theGameState's Save vtable slot, chained to whatever it held, the
Time Controls DLL's handler included), so a name stored just before the game saves and quits is never lost. Never
from the DLL's detach. The one rule for reading it is `runtime/native/b200unicode/b200names_file.h`, shared by the Unicode text DLL
and the Family History DLL, and `src/vf2_names.py`. A line is never removed: a short form no longer in the save is harmless (a new one is never made equal
to it), and the game's previous save `<N+20>` stays readable. The patcher's own writer (`vf2_names.write`) keeps the
same rule as the Virtual Villagers patcher's `vv_long_names.write`: the file's records stay first and unchanged, a new
record of a short form the file already holds is left out (the first record of a short form wins), the whole file is
flushed to the disk in a temporary file and moved over the old one (written in place when the move is refused), and a
file that is there but cannot be read is left as it is (`tests/test_names_file_append_only.py`). A line that is not valid (no mark, too long for its
room, a control character, more than 1,200 bytes) is left out; a file that cannot be read is
read as empty, and the save shows its short forms.

**Who else reads it** (`src/vf2_names.py`): the Family Tree Maker (`vf2_genealogy.load_village`: the save's names
and the Family History log's are made whole before they are matched), the Family History reader
(`vf2_family_history.whole_names`), Rename Family (a long new name gets its line; a failed rename removes a Names
file it made), Copy Player Slot (the copy takes the source's lines plus the new name's; a family it replaces has
its Names file set aside with its other files) and Back Up / Restore Saves (the Names file is slot N's file:
`vf2_save_backup.file_slot`).

### Proved (tests)

`tests/test_name_limit.py`, with the REAL test DLL on the REAL executable in Unicorn: the AUDIT table above is
every SetCanEdit / GetText call in the desktop objects; the long names' group resolves to what the generator
derives; each of the ten boxes, made by the game's own SetCanEdit from its own call site, takes 1,200 one-byte
characters and refuses the 1,201st, takes 300 four-byte characters (1,200 bytes) and nothing more, stops a run of
25-byte family emoji at 48 (1,200 bytes), counts a letter with its mark by the bytes it takes, with guard bytes
after the buffer the game allocates; another call keeps its stock limit; the four member-name sites run the game's own instructions from the
GetText call through the strncpy, and the seven family-name destinations are written by the game's GetText call,
with names that fit exactly, one byte past, 300 characters, 300 accented characters and 1,200 bytes (the
Cuneiform name; the 1,200 one-byte characters are typed in the box tests): nothing
outside each destination field or local buffer changes (guard bytes), the destination holds
`vf2_names.short_form`'s answer and the Names file the whole name; names that start alike get "..." and "2..."; a
short form opens as the whole name and comes back unchanged, after a restart too; a damaged Names file reads as
empty; DrawString and GetWidth draw and measure the fitted whole name glyph for glyph as the patcher's
`vf2_game_text`; DrawStringJustified gets it in the short form's width; a long name box draws a fitted copy and
keeps its text. `tests/test_rename_family.py` and `tests/test_copy_slot.py`: long names and the Names file.

### Live checks (not yet done)

1. New family with a 1,200-character name (type until the box stops): the box scrolls; the main screen and the slot
   menu show the whole name (with "…" where it does not fit); quit and start again: the same.
2. Adopt, date and rename a member with a long name and with a 300-character Japanese name (1,200 bytes if each takes four); open the Family Tree
   screen; let a long-named member die.
3. Turn both Unicode settings off and re-patch: the family loads and plays and shows the short forms; turn one on
   again: the whole names are back.
4. Rename Family and Copy Player Slot with a long name; Back Up Saves and Restore Saves; the Family Tree Maker
   shows whole names.
5. Use Unicode Font with Comic Sans MS: the same checks.

### Line breaking (UAX #14)

The stock `ldwFont::GetNextJustifiedLine` (the wrapper behind every dialog and the news text) ends a line that is too
long at its last space. Text in scripts written without spaces (Japanese, Chinese, Thai, Lao, Khmer, Myanmar ...) has
none, and the DLL's replacement (`ut::NextLine` in `b200unicode_text.h`, the same rule as
`vf2_game_text.next_justified_line`) now also ends a line where UAX #14 allows a break next to such a letter, and cuts
a word wider than the line:

* the line ends at the nearest of a space (the stock rule, exactly) or a place UAX #14 allows a break next to a
  letter of a script written without spaces (UAX #14 classes ID, SA, H2, H3, JL, JT, JV, CJ, EB, EM, the CJK
  punctuation blocks, or a zero width space), never next to a space or a line feed;
* kinsoku: no line starts with a closing mark (`。 、 」`, `)`; with the table also the small kana, which ICU's
  default mode lets start a line) or ends with an opening one (`「`, `(`);
* where Windows has `icu.dll` (Windows 10 version 1903 and later) the DLL loads it from System32
  (`LOAD_LIBRARY_SEARCH_SYSTEM32`, `b200icu.h`), only when a text has such a letter, and asks `ubrk_open(UBRK_LINE)`,
  which also knows the Thai, Lao, Khmer and Myanmar words; the patcher's own wrapping (`src/vf2_line_break.py`: the
  Game Text tool's preview, the translation checks) asks the same `icu.dll` first. Without it the table
  `FALLBACK_RANGES` of `src/vf2_line_break.py` (the same table as Virtual Families 1's) is used
  (`runtime/tools/gen_b200_line_break.py` writes the DLL's copy), and inside a run of Thai, Lao, Khmer or Burmese
  letters a line breaks only between words: ICU 77-1's own word lists (`runtime/word-lists`, shared by all the Fun
  Patchers and copied unchanged, SHA-256 checked by `tests/test_word_lists.py`), longest match first
  (`b200words.h`, `vf2_line_break.dictionary_breaks`). A list is read only the first time such a line is wrapped. The
  release ships the four lists and ICU's licence beside the DLL (`Unicode Text\Word Lists\`, and
  `Unicode Font Text\Word Lists\` for Use Unicode Font) and with the patcher (`word-lists\`). Chinese and Japanese
  need no list: ICU's line breaking does not use one either;
* a word wider than the whole line is cut after its longest start of whole characters that fits (at least one),
  never inside a character. The stock function does not hang on such a word, as Virtual Families 1's wrapper did: it
  answers with an empty line and eats one letter, so the letters of the word were lost one call at a time
  (`tests/test_vf2_game_text.py`, `test_line_breaking_matches_the_game`, runs the game's own code on it);
* a text with no such letter whose every word fits is laid out by the stock rule, character for character, ASCII and
  Latin-1 pixel for pixel (the same test, over random texts, in four fonts and four line widths).

Proved by `tests/test_b200_unicode_text.py` (the C++ and the Python give the same line, text by text, over fixed and
random texts of every script, the same break places, and the header equals what the generator writes; and, on a Windows
with `icu.dll`, ICU's own answers: Thai breaks between words only, no line starts with a closing mark or ends with an
opening one) and `tests/test_vf2_game_text.py`.

### The fallback chain and the Game Text tool

* A character no game font and no patcher-made letter has is drawn by Windows from the first installed face of one
  shared list (the same in `kChain` of `b200unicode.cpp` and `FALLBACK_CHAIN` of `src/vf2_glyph_render.py`, in the
  shared spec's order, checked by `tests/test_fallback_chain.py`): Segoe UI, Segoe UI Historic, Segoe UI Symbol, Segoe UI
  Emoji, Yu Gothic UI, Meiryo, Microsoft YaHei UI, Microsoft JhengHei UI, Malgun Gothic, SimSun-ExtB, Nirmala UI, Ebrima,
  Gadugi, Leelawadee UI, Myanmar Text, Javanese Text, Mongolian Baiti, Microsoft Himalaya, Microsoft Yi Baiti, Microsoft
  New Tai Lue, Microsoft Tai Le, Microsoft PhagsPa, Sylfaen, Cambria Math, Noto Sans, Noto Sans Symbols, Noto Sans
  Symbols 2, Noto Sans CJK JP, Noto Sans CJK SC, Noto Sans Math, Noto Sans Cuneiform, Noto Color Emoji, then the
  bundled fonts: Noto Serif Tangut, Unifont, Unifont Upper, Last Resort High-Efficiency. A face is used for a character
  only when its character map has it (formats 4, 12 and Last Resort's many-to-one 13); one that is not installed is
  skipped.
* **Nothing runs off the screen** (B209; the owner: "i dont care if things run out of boxes, they just need to not run
  off the screen"; the same rule as Virtual Families 1; `runtime/native/b200unicode/b200screen.inc`, the model
  `src/vf2_screen_edge.py`).
  - DrawString: a text that would leave the screen but is partly on it is moved to end at the edge. One wider than
    the screen is cut, each line, to its longest start of whole characters and "…". One taller than the screen keeps
    the lines that fit, the last one ending in "…". When not even "…" fits, the English is shown
    (`B200Tr_EnglishOf`).
  - DrawStringJustified (dialogs, events, the store): a box wider than the screen becomes the screen's width. Where
    GetNextJustifiedLine ends a line inside a word (UAX #14 next to CJK, Thai ..., or a word wider than the box), a
    line break is put, because the game's own wrapping breaks only at spaces. The box is moved to end at the edge. A
    text that wraps taller than the screen keeps the lines that fit, with "…".
  - Only text the patches or a translation bring is touched: a byte beyond ASCII, or any text while a translation is
    installed. The stock English game, and a text wholly off the screen, are drawn exactly as before.
  - The translation editor warns with the real width in the widest game font (the game's 1024-pixel screen) and has
    **Wrap to fit**, which breaks at the game's line breaks and never inside a placeholder. Check lists such lines.
  - `tests/test_screen_edge.py`: in emulation, with the real executable and GDI and a 1024 x 768 screen, the moves
    and cuts equal the model. Every translatable room at its longest, plus CJK, Arabic and emoji lines at the edges,
    centred and at the bottom, stays on the screen. The stock DrawStringJustified box is moved, and a tall paragraph
    is cut.
  - With Translations on and both Unicode settings off, `vf2tr_b200.dll` does the same itself (`runtime/native/b200tr/b200tr_screen.inc`, as VF1's vf1tr).
    It finds DrawString, DrawStringJustified, GetWidth and GetNextJustifiedLine by the Unicode text DLL's own pins,
    and writes two entry jumps only over their stock bytes, after both trampolines are made
    PAGE_EXECUTE_READWRITE (DEP). The cut is "...", because the stock fonts have no "…".
* **Shaped and right-to-left scripts** (B209; the shared spec's row 3, the rule of Virtual Villagers and Virtual
  Families 1). Before, Arabic, Hebrew, Syriac, Thaana, the Indic scripts, Thai, Lao, Tibetan, Myanmar, Khmer,
  Mongolian and the other scripts whose letters change shape or run right to left were drawn one whole character at
  a time, each in its isolated form and in logical order.
  - A RUN of them is now drawn as one piece: whole characters of one script group, and the spaces between two of its
    words, at most 64 characters and 380 bytes, else cut at its last space (`runtime/native/b200unicode/b200shape.h`,
    `src/vf2_shaping.py`).
  - ExtTextOutW draws the run's text, so Uniscribe shapes it (joining forms, ligatures, conjuncts, stacked marks) and
    puts it in visual order (bidi, left-to-right base), as Windows draws it in its own windows.
  - The face is the first of the chain that has every letter of the run. The run is drawn at the font's em on its
    baseline row and cut to its extent. It goes into the glyph room by its bytes (`RunGlyph`;
    `vf2_game_text.GameFont.run_glyph`).
  - DrawString, DrawChars and GetWidth step over a run as one piece.
  - DrawStringJustified (dialogs, events, the store) gets a run as one mapped character: the longest start of it,
    ending at a space, that fits the paragraph's width. A longer phrase then goes on the next line in its own visual
    order, and the stock wrapping places everything as before.
  - A run of one character, a run no face has whole, or one wider than the font's sheet is drawn a character at a
    time, as before. Text with no such letter is drawn exactly as before.
  - The line breaker (GetNextJustifiedLine) still measures characters one at a time.
  - Typing and Backspace work per whole character, as before.
  - `tests/test_shaping.py`: the C and Python rules find the same runs. In emulation, with the real executable and
    GDI, DrawString, GetWidth and the stock DrawStringJustified give the patcher's pieces, places and pixels.
* **Colour emoji** (B209; the shared spec's row 3, the same rule as Virtual Families 1 and Fish and Plant Tycoon).
  A whole character drawn from a colour font is drawn by DirectWrite and Direct2D in its own colours
  (`runtime/native/b200unicode/b200colour.inc`, `src/vf2_glyph_color.py`). That covers an emoji shown as a picture
  (`src/vf2_emoji.py`: Emoji_Presentation, U+FE0F, a keycap, a skin tone or a tag character, and never U+FE0E),
  taken from the first colour font of the chain that has it (Segoe UI Emoji, then Noto Color Emoji). It also
  covers any character whose chain face has a COLR, CBDT, sbix or SVG table.
  - It is drawn at the regular weight and the game font's em, on its baseline row, with grayscale anti-aliasing.
    The cell is the advance, cut as the black-and-white letters are.
  - A drawing with no colour of its own (a flag's two letters) is drawn by GDI and tinted as any letter.
  - The cell goes into the font's sheet with its own colours. The game's tint (its colour ANDed with every pixel) is
    never applied to it: every tinted copy of the sheet holds the cell unchanged (`StampColour`, run by DrawString
    and DrawChars and before DrawStringJustified). The text's alpha still applies.
  - Without Direct2D or DirectWrite (`LoadLibraryExW` from System32 fails, or a factory cannot be made), nothing of
    this runs, and every character is drawn by GDI in one colour as before.
  - `tests/test_colour_emoji.py` runs the DLL's own drawing through 32-bit rundll32 with this machine's real
    Direct2D and compares every pixel with the Python. It also runs the game's DrawString with the real executable
    in emulation: every other glyph is pixel-identical and tinted, the emoji are untinted in any text colour (a new
    one too), and a failed start draws everything by GDI.
* Every Windows face is drawn on the game font's baseline (TA_BASELINE at `gdi.top` + Segoe UI's ascent, the row
  Use Unicode Font already used: `unicode_baseline`, the DLL's `FontRec.base`). For Segoe UI faces that is the very
  same drawing as before; a face with another ascent (the bundled fonts, Cambria Math) now sits where the game's
  letters do instead of floating above or below the line.
* **Bundled fonts** (`runtime/fonts`, `runtime/fonts/README.md` lists each source, version, SHA-256 and licence;
  `tests/test_bundled_fonts.py` checks them): Noto Sans Cuneiform 2.001 (OFL), Noto Serif Tangut 2.170 (OFL), GNU
  Unifont 18.0.01 and Unifont Upper 18.0.01 (OFL 1.1 or GPL 2+ with the font embedding exception; GnuPG-verified),
  Last Resort High-Efficiency 18.000 (OFL). The release ships them with their licences in `Unicode Text\Fonts\` (and
  `Unicode Font Text\Fonts\` for Use Unicode Font); `B200Unicode_Startup` adds each with `AddFontResourceExW`
  (`FR_PRIVATE`: this game only, never installed in Windows), and the patcher's Game Text preview loads the same files
  the same way (`vf2_glyph_render.load_bundled_fonts`). Unifont and Last Resort have a glyph for every code point, so
  the bundled faces only draw code points that are assigned and neither controls nor surrogates (`UT_ASSIGNED` /
  `vf2_unicode_tables.ASSIGNED`); the rest keep the missing-glyph box. Every assigned code point of Unicode 18.0 is
  drawn by some face of the chain (Last Resort alone covers all of them, with its block symbols): a script no font has
  (Jurchen, Seal, CJK Extension J) shows Last Resort's symbol for its block, not a box.
  GNU Unifont, a thin 16-pixel design, is made to look like the game's letters (the owner's decision, B209). As a
  fallback face it is drawn at the size that gives its "H" the height of Segoe UI's "H"; GDI scales its outlines
  with grey anti-aliasing, which smooths them (`UnifontPx`, `vf2_glyph_render.unifont_px`). For a bold game font its
  strokes are then thickened by (size + 7) / 14 pixels (synthetic bold; `vf2_glyph_render.embolden`), before the
  font's alpha levels. Every other face is drawn as before.
* **Unicode 18.0.0 tables**: `runtime/tools/gen_b200_unicode_tables.py` reads `UnicodeData.txt`
  (`https://www.unicode.org/Public/18.0.0/ucd/`, SHA-256 `0736451de439ae7baf1425136617da495e09ee5afbe6e394374db7009ea08950`,
  Unicode licence `runtime/fonts/UNICODE-LICENSE.txt`) and writes `EXTEND`, `COMPOSE` and `ASSIGNED` for the patcher
  (`src/vf2_unicode_tables.py`) and the DLL (`b200unicode_tables.h`), the same whatever Python runs them.
* The Tools tab entry is **Game Text...** (B207 called it Game Font Text). Besides every game font, colours, wrapping,
  the character picker with its (game font) / (patcher-made) / (drawn by Windows: face) / (missing: box) labels and
  "As Use Unicode Font draws it", it has **As the stock game shows it**: the text is drawn one stored byte at a time
  from the sheet by the stock rule, a byte the font lacks showing the `!` of glyph 0 (`vf2_game_text.stock_font`).

### The other DLLs

* The Family History DLL (vf2history_b200.dll) writes WHOLE names into the log, as Virtual Families 1's does: a
  stored name that ends with "..." is looked up in the slot's Names file the way the draw path looks it up (the
  current slot's file first, then the others'; the file read again when a short form is not yet known, since the
  Unicode text DLL writes it the moment a name is typed). A name the file does not hold, or no file, is logged
  as the save holds it. The log is UTF-8: every name and game text it writes is read per sequence (a valid UTF-8
  sequence stays, any other byte is its Windows-1252 character) and written as UTF-8, so a name stored with an
  accented Latin letter as one byte ("Zo" EBh) reads "Zoë" in any editor; a log an earlier build wrote with those
  bytes is read the same way (the remarriage lookup, the patcher's readers). The patcher's readers (`vf2_family_history.whole_names`, the Family Tree Maker)
  still expand old short forms from the Names file. The two record buffers are heap buffers of 64 KB each, every
  write into them bounded (`tests/b200_history_scenarios.py`: a 1,200-character and a 1,200-byte name logged whole
  through the game's own hooks, with guard bytes after every heap buffer).
* Copy and Paste in Text Boxes (vf2clip_b200.dll) cuts a paste into a name box (a box whose limit is the 1,200
  bytes only the long names give) at those bytes as stored, with no character cap, at a character's start. Any
  other box is cut as before, at its own byte limit. With both Unicode settings off a paste keeps only the characters
  the stock fonts draw, one byte each ("what the fonts draw": ASCII 20h..7Eh and Latin-1 A2h..FFh, derived from the
  font tables in `src/vf2_game_fonts.json` by `tests/test_clip_text_boxes.py`; the stock fonts have nothing in
  80h..A1h, so the euro, curly quotes and the no-break space are left out, never turned into a blank). The limit is `runtime/native/b200unicode/b200name_limit.h`, the
  one C copy of `NAME_BOX_BYTES`, written by `runtime/tools/gen_b200_name_limit.py` from `src/vf2_game_text.py` and
  checked by `tests/test_name_limit.py`.
* Typing in any box agrees with a paste: when a typed character is refused (the box's bytes, or a box's width),
  every following code point of the same character (a combining mark, a ZWJ and what it joins, a variation
  selector, an emoji modifier) is refused too, so it never lands on the box's last character or starts a character
  with nothing before it (`tests/test_b200_unicode_dll.py`, `test_a_mark_after_a_character_refused_*`;
  `tests/test_clip_text_boxes.py`, `test_typing_and_a_paste_agree`).
* A name box scrolls: its Draw (`UniBoxDraw`) hands the stock Draw a fitted copy, so the stock Draw's own loop that
  cuts a box being typed into a byte at a time until it fits never cuts the name. A box with no font of its own (the
  family member screen's) is fitted in the game window's font, the one the stock Draw uses (`ldwGameWindow::Get`
  and `GetFont`, the stock Draw's own calls: sites `WINDOW_GET`, `WINDOW_FONT`). Before, such a box was drawn by
  the stock code directly, which cut every character typed past the box's width and left the zero-width marks
  after it ("สวัสดี" became "สัี"; `tests/test_name_limit.py`,
  `test_a_name_box_without_its_own_font_keeps_what_is_typed`).
* Every other editable box (the Family Tree note, the credit code box, the developers' animation tool and day/night
  test dialog) does not scroll. `UniHandleKey` refuses a typed character (`Refuse`, its marks with it) when the text
  would no longer fit the box the way the stock Draw measures it while the box is editable (+24h): the hooked
  GetWidth at the box's scale (+58h) in its font, or the game window's for a box without one, from left + margin
  (alignment 0) or centred (1), against the right edge; alignment 2 never cuts. So the stock cut loop never cuts
  typed text (`test_a_box_without_its_own_font_that_is_not_a_name_box_refuses_whole_characters`). Typing goes a
  code point at a time: a character whose base fits keeps its base when a later modifier does not fit (as at the
  byte limit); a paste goes in whole characters.
