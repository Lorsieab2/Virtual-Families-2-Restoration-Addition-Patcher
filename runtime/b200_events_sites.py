"""Custom Events: the places of the B200 Virtual Families 2 executable that vf2customevents_b200.dll itself uses, for a
player's e-mail events (b200customevents_mail.inc) and for a question with 5 to 7 answers in one popup
(b200customevents_answers.inc).

The executable plays every bought Custom Event as a popup once the store is closed (it is told nothing about e-mails), so
the DLL carries an e-mail event itself: it keeps it in mail.dat and puts a letter of the game's own e-mail events (type 1)
on the family's computer. The game's queue is ten numbers in theGameState (+261D4h), each letter type at most once;
the letters are not saved with the game, so the DLL puts the letter back while one of its events waits.

* ev_mail_waiting: theGameState::EmailMessageInQueue(type), a whole function: is a letter of that type waiting;
* ev_queue_mail: theGameState::QueueEmailMessage(type), a whole function: adds it to the first free place, unless one of
  that type waits already (its call at +0Bh is ev_mail_waiting);
* ev_game_state: theGameState::Get(), whole: the game state's pointer is the 32-bit field at +24h. The DLL reads the
  pointer and never calls Get (which would make a game state when there is none).

For the answers, the dialog and button functions the executable's own popup uses: ldwDialog::DoModal (its first five bytes
are changed only while that popup is being opened), ldwScene::AddControl and RemoveControl, ldwButton's constructor and
SetText, and ldwFont::GetWidth.

For a like or a dislike, theStringManager::GetString: the game's own words for them, as the game shows them.

For a health of 0, CVillagerState::SetHealth: how the game marks a death. Without it nobody dies, and the event says so.

A pattern is the function's exact bytes, "??" where a relocated field or a call's displacement sits. The DLL holds no game
address: it looks for each pattern in the live executable, and uses none of the first MAIL_PIN_COUNT unless every one of
them is found exactly once and the queue's call goes to ev_mail_waiting (an e-mail event is then refused before anything is
charged), and none of the answers' unless every one of those is (the answers then come on two popups); without GetString the words
are the game's English ones.
runtime/tools/gen_b200_events_sites.py proves all this on the executables and renders the C header.
"""
from __future__ import annotations

from typing import NamedTuple


class Pin(NamedTuple):
    name: str
    pattern: str
    note: str


PINS = (
    Pin("ev_mail_waiting",
        "55 8B EC 56 8B 75 08 33 C0 81 C1 D4 61 02 00 90 8B 11 85 D2 74 0D 3B D6 74 10 40 83 C1 04 83 F8 0A 7C ED 32 C0 "
        "5E 5D C2 04 00 B0 01 5E 5D C2 04 00",
        "whole theGameState::EmailMessageInQueue(int) thiscall, ret 4: al 1 when the type is one of the ten"),
    Pin("ev_queue_mail",
        "55 8B EC 56 57 8B 7D 08 8B F1 57 E8 ?? ?? ?? ?? 84 C0 75 27 33 C0 8D 8E D4 61 02 00 0F 1F 40 00 83 39 00 74 0F "
        "40 83 C1 04 83 F8 0A 7C F2 5F 5E 5D C2 04 00 89 BC 86 D4 61 02 00 5F 5E 5D C2 04 00",
        "whole theGameState::QueueEmailMessage(int) thiscall, ret 4"),
    Pin("ev_game_state",
        "55 8B EC 6A FF 68 ?? ?? ?? ?? 64 A1 00 00 00 00 50 51 A1 ?? ?? ?? ?? 33 C5 50 8D 45 F4 64 A3 00 00 00 00 A1 ?? "
        "?? ?? ?? 85 C0 75 3D 68 FC 61 02 00 E8 ?? ?? ?? ?? 83 C4 04 89 45 F0 C7 45 FC 00 00 00 00 85 C0 74 1B 8B C8 E8 "
        "?? ?? ?? ?? A3 ?? ?? ?? ?? 8B 4D F4 64 89 0D 00 00 00 00 59 8B E5 5D C3 33 C0 A3 ?? ?? ?? ?? 8B 4D F4 64 89 0D "
        "00 00 00 00 59 8B E5 5D C3",
        "whole theGameState::Get()"),
    Pin("ev_do_modal",
        "55 8B EC 53 8A 5D 0C 56 8B F1 57 8B 7D 08 6A 01 89 7E 08 88 5E 0C E8 ?? ?? ?? ?? 84 DB 75 0D 56 E8 ?? ?? ?? ?? "
        "8B C8 E8 ?? ?? ?? ?? E8 ?? ?? ?? ?? 89 46 10 8B 06 8B CE FF 50 10 8B 06 8B CE FF 50 14 8B 4E 10 E8 ?? ?? ?? ?? "
        "8B 06 8B CE 8B 40 28 FF D0 84 C0 75 17 8B 4E 10 E8 ?? ?? ?? ?? 84 C0 75 0B 8B CF E8 ?? ?? ?? ?? 84 C0 75 C6 6A "
        "00 8B CE E8 ?? ?? ?? ?? 8B 06 8B CE FF 50 30 8B 06 8B CE FF 50 2C 5F 5E 5B 5D C2 08 00",
        "whole ldwDialog::DoModal(scene, bool) thiscall, ret 8: the loop ends when the dialog's +28h says true, and "
        "its +2Ch gives the answer"),
    Pin("ev_add_control",
        "55 8B EC 51 53 56 57 6A 08 8B F9 E8 ?? ?? ?? ?? 8B 5D 08 8B D0 83 C4 04 89 55 FC 85 D2 74 0D 8B 4F 04 8B 49 18 "
        "89 1A 89 4A 04 EB 02 33 D2 8B 47 04 8B CF 89 50 18 8B 33 E8 ?? ?? ?? ?? 0F B6 C0 8B CB 50 FF 56 14 5F 5E 5B 8B "
        "E5 5D C2 04 00",
        "whole ldwScene::AddControl(control) thiscall, ret 4: first in the list at [scene +4] +18h"),
    Pin("ev_remove_control",
        "55 8B EC 56 8B 75 08 33 D2 57 8B 79 04 8B 47 18 85 C0 74 36 39 30 74 18 8B D0 8B 40 04 85 C0 75 F3 8B 06 8B CE "
        "6A 00 FF 50 14 5F 5E 5D C2 04 00 8B 48 04 85 D2 74 05 89 4A 04 EB 03 89 4F 18 6A 08 50 E8 ?? ?? ?? ?? 83 C4 08 "
        "8B 06 8B CE 6A 00 FF 50 14 5F 5E 5D C2 04 00",
        "whole ldwScene::RemoveControl(control) thiscall, ret 4: also when it is not in the list"),
    Pin("ev_button",
        "55 8B EC 6A FF 68 ?? ?? ?? ?? 64 A1 00 00 00 00 50 51 53 56 57 A1 ?? ?? ?? ?? 33 C5 50 8D 45 F4 64 A3 00 00 00 "
        "00 8B F9 89 7D F0 8B 5D 08 53 E8 ?? ?? ?? ?? 6A 78 C7 45 FC 00 00 00 00 C7 07 ?? ?? ?? ?? E8 ?? ?? ?? ?? 8B F0 "
        "83 C4 04 89 75 08 C6 45 FC 01 85 F6 0F 84 F0 00 00 00 8B 45 18 8B CE C7 06 ?? ?? ?? ?? 89 5E 04 C7 46 08 00 00 "
        "00 00 C7 46 0C 00 00 00 00 C7 46 10 00 00 00 00 C7 46 14 00 00 00 00 C7 46 18 00 00 00 00 C7 46 1C 00 00 00 00 "
        "89 46 20 8A 45 1C 89 7E 24 C7 46 28 00 01 00 00 66 C7 46 2C 00 FF 88 46 2E 8B 45 0C C7 46 30 00 00 00 00 C7 46 "
        "34 00 00 00 00 C6 46 38 00 C7 46 40 01 00 00 00 C7 46 44 01 00 00 00 C7 46 48 01 00 00 00 C7 46 4C 01 00 00 00 "
        "C7 46 50 00 00 00 00 C7 46 54 00 00 00 00 C7 46 58 00 00 00 00 C6 46 5C 00 C7 46 60 00 00 00 00 C7 46 64 00 00 "
        "00 FF C7 46 68 00 00 00 FF C7 46 6C 00 00 00 FF C7 46 70 00 00 00 00 C7 46 74 00 00 00 00 89 46 3C 8B 45 10 89 "
        "46 08 8B 45 14 89 46 0C FF 75 14 C6 45 FC 02 FF 75 10 E8 ?? ?? ?? ?? A1 ?? ?? ?? ?? 89 46 2A 89 77 10 EB 07 C7 "
        "47 10 00 00 00 00 8B C7 8B 4D F4 64 89 0D 00 00 00 00 59 5F 5E 5B 8B E5 5D C2 18 00",
        "whole ldwButton::ldwButton(id, picture, x, y, scene, bool) thiscall, ret 18h: a 14h-byte object"),
    Pin("ev_button_text",
        "55 8B EC 8B 51 10 8B 45 14 FF 75 18 FF 75 08 89 42 6C 8B 51 10 8B 45 0C 89 42 64 8B 51 10 8B 45 10 89 42 68 E8 "
        "?? ?? ?? ?? 5D C2 14 00",
        "whole ldwButton::SetText(text, three colors, font) thiscall, ret 14h"),
    Pin("ev_text_width",
        "55 8B EC 83 EC 14 8B 49 04 89 4D FC 53 85 C9 0F 84 8C 00 00 00 8B 01 8B 00 FF D0 84 C0 0F 84 7E 00 00 00 8B 5D "
        "08 85 DB 74 77 8A 03 0F 57 C0 8B 4D FC 56 57 33 F6 33 FF 0F 11 45 EC 84 C0 74 4A 3C 0A 75 0D 85 F6 74 05 3B F7 "
        "0F 4F FE 33 F6 EB 31 8B 4D FC 0F BE C0 8B 11 8D 4D EC 51 8B 4D FC 50 FF 52 04 8B 4D FC 8B 41 08 2B 45 EC 03 45 "
        "F4 66 0F 6E C0 0F 5B C0 F3 0F 59 45 0C F3 0F 2C C0 03 F0 8A 43 01 43 84 C0 75 B6 3B F7 0F 4E F7 85 F6 74 03 2B "
        "71 08 5F 8B C6 5E 5B 8B E5 5D C2 08 00 33 C0 5B 8B E5 5D C2 08 00",
        "whole ldwFont::GetWidth(text, scale) thiscall, ret 8"),
    Pin("ev_get_string",
        "55 8B EC 8B 4D 08 85 C9 75 09 B8 ?? ?? ?? ?? 5D C2 04 00 8D 41 FF 3D ?? ?? ?? ?? 77 23 8B 04 8D ?? ?? ?? ?? 85 "
        "C0 74 18 39 08 75 14 8B 48 0C 85 C9 74 06 8B C1 5D C2 04 00 8B 40 08 5D C2 04 00 B8 ?? ?? ?? ?? 5D C2 04 00",
        "whole theStringManager::GetString(id): static, stdcall, ret 4 (the largest id at +17h is open: the patcher's own "
        "records raise it)"),
    Pin("ev_set_health",
        "55 8B EC 8B 45 08 89 41 0C 85 C0 7F 11 8B 45 0C C7 41 0C 00 00 00 00 E9 19 00 00 00 90 90 83 F8 64 7E 07 C7 41 "
        "0C 64 00 00 00 C7 41 10 FF FF FF FF 5D C2 08 00 89 41 10 60 51 E8 ?? ?? ?? ?? 83 C4 04 61 5D C2 08 00",
        "whole CVillagerState::SetHealth(health, cause) thiscall, ret 8, with the patcher's own call for Revive after a "
        "cause of death is stored"),
)
# Calls inside a pattern: (pin, offset of the E8 byte, the pin of the function it goes to).
CALLS = (("ev_queue_mail", 0x0B, "ev_mail_waiting"),)
# 32-bit addresses inside a pattern: (pin, offset of the field, its other places with the same value).
GLOBALS = (("ev_game_state", 0x24, (0x4F, 0x65)),)

MAIL_PIN_COUNT = 3            # the first pins are the e-mail's, the next ones the answers', the next the words', the last SetHealth
ANSWER_PIN_COUNT = 6
# Bytes at a function's start that another of the patcher's DLLs may have replaced with a jump to its own function before
# the pattern is looked for (Unicode Text: ldwFont::GetWidth, runtime/b200_unicode_sites.py). The DLL takes any bytes
# there, and then calls that function through it; an executable file must hold the exact bytes of the pattern.
ENTRY_TAKEN = {"ev_text_width": 5}
OPEN_NUMBERS = {"ev_get_string": (0x17,)}   # numbers inside a pattern that differ between the patcher's executables
GAME_STATE_FIELD = 0x24       # in ev_game_state
MAIL_QUEUE = 0x261D4          # theGameState: the letters waiting (ten 32-bit types, 0 none)
MAIL_PLACES = 10
MAIL_EVENT = 1                # the letter type of the game's own e-mail events (FireEmailEvent when it is opened)
SAVE_SLOT = 0x25B20           # theGameState: the save's number
