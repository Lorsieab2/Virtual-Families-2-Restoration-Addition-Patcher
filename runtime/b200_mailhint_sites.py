"""Mail Hint Names the Person (part of Fix Vanilla Game Bugs): every site in the B200 Virtual Families 2 executable
(core variant) that vf2mailhint_b200.dll uses.

The stock bug (each step traced in the core executable; tests/test_b200_mail_hint.py runs the game's own code):
clicking the envelope that floats at the top right when an e-mail is waiting (theMainScene::HandleMouseDown: nobody
under the mouse, CFloatingAnim::PointOnAnimation(point, 1Eh, 1)) clears the selection, moves the view to the
computer and shows the hint line eString_DropPeepForEmail (id 71Fh) through CDealerSay::Say(StringId, int) with -1.
That overload copies the line as it is (theStringManager::GetString, then strncpy 0FFh), so the player reads
"Drag {him/her} to the computer to read message!". The game has the overload that fills a person's words,
CDealerSay::Say(StringId, const char *name, EGender, const char *name2) (theStringManager::GetStringFromNameGender
Template: "{a/b}" gives a for EGender 0, a man, and b for 1, a woman; a translation's line, the record's override, is
filled the same way), but this one call does not use it. Virtual Families 1 has the same bug (its Fun Patcher's #165).

Who the hint means (the Virtual Families 1 fix's rule): the family member selected before the click, else the one
family member at home; with no one to name, "him/her" without its braces. The click itself clears the selection
before the hint (CheckForVillagerClick starts with SetNoFocus and gives -1 with nobody under the mouse; the envelope
path copies that -1 to theGameState+25CC8h and calls SetNoFocus again), so the DLL keeps it from the start of the
click: in the pinned run `edi` holds theGameState+25CC4h, the selection before the click, from the load at +1Bh
until the CheckForVillagerClick call (+3Dh), which the DLL retargets to a two-instruction thunk that stores edi and
jumps to the game's own function.

A family member is one of the 30 household slots (CVillagerManager+1CC70h, 1CC0Ch each; slots 30.. are visitors)
that is active (+1BB84h), has not left home (+1BB88h: college, boarding school, moved out) and is alive (health
+6B00h above 0) and whose byte +1BB50h is clear: exactly the conditions CheckForVillagerClick itself reads before
anyone can be clicked, so the hint only counts people the player could click. Slots 30.. (visitors) never count, even
when one of them was selected. Their sex is EGender +6A58h (0 male, 1 female), the field the computer's own "is not
feeling up to this." line passes to CDealerSay::Say(StringId, EGender).

The DLL (started by vf2outfits_b200.dll, which the executable's loader starts while Fix Vanilla Game Bugs is on; the
patcher ships it only with that setting on) retargets two calls of the pinned run:
* CALL_CHECK_CLICK: a thunk keeps edi (the selection before the click), then jumps to CheckForVillagerClick;
* CALL_SAY_HINT: with a person to name, the game's own CDealerSay::Say(id, name, EGender, "") shows the line (the
  game fills "{him/her}", or a translation's own "{le/la}", for that person); with no one, the game's own
  Say(id, -1) shows it and each "{a/b}" (or "{a/2/b}") in the line becomes "a/b". Any other brace ("{name}") is kept.

Like every B200 companion it holds NO game address: each pin is the exact bytes of the B200 link output (core variant)
with wildcards where a relocated field or a call/jmp rel32 displacement sits; the DLL finds every pin in the live image
exactly once and derives each address from where it was found. runtime/tools/gen_b200_mailhint_sites.py proves every
pin and derivation with capstone + pefile and renders the C header the DLL is built from.
"""
from __future__ import annotations

import b200_history_sites as H

IMAGE_BASE = H.IMAGE_BASE
PATCHER_FOLDER = H.PATCHER_FOLDER
DLL_NAME = "vf2mailhint_b200.dll"
STARTUP_EXPORT = "B200MailHint_Startup"
STATUS_EXPORT = "B200MailHint_Status"
STATUS_MAGIC = 0x484D3242               # 'B2MH'

# The line (the prover checks its key and English in the executable's string table).
HINT_ID = 0x71F
HINT_KEY = "eString_DropPeepForEmail"
HINT_ENGLISH = "Drag {him/her} to the computer to read message!"
FLOATING_MAIL = 0x1E                    # CFloatingAnim's envelope (PointOnAnimation's second argument)
SAY_LINE_BYTES = 0xFF                   # Say copies or fills at most 0FFh bytes into CDealerSay+0
SAY_TIMER = 0x100                       # CDealerSay+100h: the second the line goes away (GetSecondsFromGameStart + 5)
HINT_BYTES = 0x100                      # the line's room in CDealerSay, with its nul

# Layout constants (each an operand of the pinned code; the prover's cross-checks).
GS_FOCUS = 0x25CC4                      # theGameState: the selected family member (-1: none)
GS_LAST_FOCUS = 0x25CC8
VILLAGER_ARRAY_OFFSET = H.VILLAGER_ARRAY_OFFSET
VILLAGER_STRIDE = H.VILLAGER_STRIDE
HOUSEHOLD_SLOTS = H.HOUSEHOLD_SLOTS
VILLAGER_ACTIVE = H.VILLAGER_ACTIVE
VILLAGER_LEFT_HOME = H.VILLAGER_LEFT_HOME
VILLAGER_GENDER = H.VILLAGER_GENDER
VILLAGER_NO_CLICK = 0x1BB50             # a byte: while it is set CheckForVillagerClick skips the member ([esi-38h])
VILLAGER_NAME = H.VILLAGER_NAME
VILLAGER_HEALTH = H.VILLAGER_HEALTH
CLICK_SLOTS = 0x24                      # CheckForVillagerClick looks at slots 24h..0 (1Dh..0 without its last flag)
FEMALE = 1                              # EGender: 0 male, 1 female (Say(StringId, EGender) picks "eSayHe" + (g != 0))

SEARCH = H.SEARCH
Pin = H.Pin

PINS = [
    Pin("ms_mail_click", 0x49FD44, (
        "8B5614894E2889462C898EB80000008986BC000000894E3C8946408BBAC45C020083FFFF740C89BAC85C02008B450C8B"
        "4D086A016A015051B9906F7000E84A5202008B4E148981C45C02008B461483B8C45C0200FF744D8B4508B9B040700089"
        "86B80000008B450C684A080000C6465501C7466C000000008986BC000000E8C9C7000084C075136A006A00684A080000"
        "B9B0407000E8A2C20000684A080000E9CD0100008B4D088B550CC74660FFFFFFFFA1E8C0B60003C18945E8A1ECC0B600"
        "03C2803DFCC0B600008945EC75126A01B9E8C0B600E892E502008B550C8B4D085251B958AA5D00E8F06DF6FF8BF885FF"
        "742B57B958AA5D00E8CF6EF6FF57B900407000E814BB0000B0018B4DF464890D00000000595F5E8BE55DC208006A016A"
        "1EFF750CB9F0FB6600FF7508E87B48FCFF84C00F84940000008B4E148B81C45C02008981C85C0200B9906F7000E8BA6C"
        "0200A1ECC0B600B9E8C0B6008B3DE8C0B6006A00681104000068680600008945E4E8A6E30200A1E8C0B600B9E8C0B600"
        "8B35ECC0B6008945EC8B45E4893DE8C0B600A3ECC0B600E8E0E30200B9E8C0B600E856E6020056FF75ECB9E8C0B600E8"
        "28E602006AFF681F070000B9C0FB6500E8B734FBFF"
    ), SEARCH, "theMainScene::HandleMouseDown, a click in the world: edx = theGameState ([esi+14h]); edi = the "
               "selection before the click (+25CC4h, +1Bh), kept in +25CC8h when not -1; CheckForVillagerClick "
               "(+3Dh, ecx the villager manager +39h) stores who is under the mouse in +25CC4h; nobody (-1): the "
               "ball, then the envelope (PointOnAnimation(point, 1Eh, 1), +12Ch): +25CC8h = +25CC4h (-1), "
               "SetNoFocus, the view to the computer, and CDealerSay::Say(71Fh, -1) (+1C0h). edi is not written "
               "between +1Bh and +3Dh."),
    Pin("vm_check_click", 0x4C4FD0, (
        "558BEC83EC2453568BD957895DF4E86D1B000083CAFF8DB3F88703000BC28955FC807D1400BF1D0000008945F8B82400"
        "00000F45F869C70CCC010003F00F1F00807EFC000F84B5000000803E000F85AC000000807EC8000F85A200000083BE78"
        "AFFEFF000F8E950000008B46CC8D4DEC2B05E8C0B6008B5ED02B1DECC0B600518D8E7844FEFF894514E86263FFFF8B4D"
        "148BD0394D087C648B0203C13945087F5B8B42048B4D0C03C33BC87F4F33C081BECCAEFEFF180100000F9CC08D04850E"
        "0000002BD83BCB7C338D45E4508D8E7844FEFFE8A867FFFF8B4DF83948047E1C8D45DC508D8E7844FEFFE89167FFFF8B"
        "D78955FC8B40048945F8EB038B55FC81EE0CCC010083EF010F8932FFFFFF5F5E5B83FAFF7417807D100074118B45F469"
        "CA0CCC0100C68401F5870300018BC28BE55DC21000"
    ), SEARCH, "Whole CVillagerManager::CheckForVillagerClick(ldwPoint, bool, bool) thiscall, ret 10h: SetNoFocus "
               "(+0Eh) first, then slots 24h (1Dh) .. 0 (esi = manager + 387F8h + slot * 1CC0Ch: villager + 1BB88h) "
               "that are active ([esi-4]), not left home ([esi]), not [esi-38h] and alive ([esi-15088h] > 0) and "
               "under the point; returns the slot or -1."),
    Pin("ds_say_line", 0x4533C0, (
        "558BEC568BF1E8D5530500FF75088BC8E86B5505008B4D0C85C9791168FF0000005056E85844080083C40CEB15515068"
        "10574F0068FF00000056E831CCFFFF83C414E8196204008BC8E82224020083C0058986000100005E5DC20800"
    ), SEARCH, "Whole CDealerSay::Say(StringId, int) thiscall, ret 8: GetString(id) (+10h); a negative int: "
               "strncpy(this, line, 0FFh) as it is (+23h), else _snprintf \"%s %d\"; the timer +100h = "
               "GetSecondsFromGameStart + 5."),
    Pin("ds_say_person", 0x453420, (
        "558BEC837D1000566A01FF75140F94C08BF16A000FB6C050FF750CFF750868FF00000056E8575305008BC8E840550500"
        "E8CB6104008BC8E8D423020083C0058986000100005E5DC21000"
    ), SEARCH, "Whole CDealerSay::Say(StringId, const char *name, EGender, const char *name2) thiscall, ret 10h: "
               "theStringManager::GetStringFromNameGenderTemplate(this, 0FFh, id, name, EGender == 0, 0, name2, 1) "
               "(+2Bh), then the timer +100h."),
]

# The calls the DLL retargets: name -> (pin, offset of the E8 byte, the function the stock call goes to).
CALL_HOOKS = {
    "CALL_CHECK_CLICK": ("ms_mail_click", 0x3D, "CHECK_CLICK"),
    "CALL_SAY_HINT": ("ms_mail_click", 0x1C0, "SAY_LINE"),
}
CALL_KINDS = {"CALL_CHECK_CLICK": "keep", "CALL_SAY_HINT": "say"}
# Functions: name -> the pin that is the whole function (its first byte).
FUNCTIONS = {"CHECK_CLICK": "vm_check_click", "SAY_LINE": "ds_say_line", "SAY_PERSON": "ds_say_person"}
# The same functions found where the pinned code calls them: name -> ((pin, offset of the E8 byte), ...); every
# derivation of a name agrees.
CALL_TARGETS = {
    "CHECK_CLICK": (("ms_mail_click", 0x3D),),
    "SAY_LINE": (("ms_mail_click", 0x1C0),),
}
# Globals read from a relocated 32-bit field: name -> (pin, offset of the field).
GLOBALS = {"VILLAGER_MANAGER": ("ms_mail_click", 0x39)}
# Their values in the core variant (the prover checks the derivations give these).
CORE_VALUES = {
    "CHECK_CLICK": 0x4C4FD0, "SAY_LINE": 0x4533C0, "SAY_PERSON": 0x453420, "VILLAGER_MANAGER": 0x706F90,
}

ADDRESS_CONSTANTS = tuple(FUNCTIONS) + tuple(GLOBALS) + tuple(CALL_HOOKS)
CORE_ONLY_CONSTANTS = ("IMAGE_BASE",)
