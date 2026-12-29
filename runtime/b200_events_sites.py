"""Custom Events: the places of the B200 Virtual Families 2 executable that vf2customevents_b200.dll itself uses, for a
player's e-mail events (b200customevents_mail.inc).

The executable plays every bought Custom Event as a popup once the store is closed (it is told nothing about e-mails), so
the DLL carries an e-mail event itself: it keeps it in mail.dat and puts a letter of the game's own e-mail events (type 1)
on the family's computer. The game's queue is ten numbers in theGameState (+261D4h), each letter type at most once;
the letters are not saved with the game, so the DLL puts the letter back while one of its events waits.

* ev_mail_waiting: theGameState::EmailMessageInQueue(type), a whole function: is a letter of that type waiting;
* ev_queue_mail: theGameState::QueueEmailMessage(type), a whole function: adds it to the first free place, unless one of
  that type waits already (its call at +0Bh is ev_mail_waiting);
* ev_game_state: theGameState::Get(), whole: the game state's pointer is the 32-bit field at +24h. The DLL reads the
  pointer and never calls Get (which would make a game state when there is none).

A pattern is the function's exact bytes, "??" where a relocated field or a call's displacement sits. The DLL holds no game
address: it looks for each pattern in the live executable, and uses none of them unless every one is found exactly once
and the queue's call goes to ev_mail_waiting; an e-mail event is then refused before anything is charged.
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
)
# Calls inside a pattern: (pin, offset of the E8 byte, the pin of the function it goes to).
CALLS = (("ev_queue_mail", 0x0B, "ev_mail_waiting"),)
# 32-bit addresses inside a pattern: (pin, offset of the field, its other places with the same value).
GLOBALS = (("ev_game_state", 0x24, (0x4F, 0x65)),)

GAME_STATE_FIELD = 0x24       # in ev_game_state
MAIL_QUEUE = 0x261D4          # theGameState: the letters waiting (ten 32-bit types, 0 none)
MAIL_PLACES = 10
MAIL_EVENT = 1                # the letter type of the game's own e-mail events (FireEmailEvent when it is opened)
SAVE_SLOT = 0x25B20           # theGameState: the save's number
