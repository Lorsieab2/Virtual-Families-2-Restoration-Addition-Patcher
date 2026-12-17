"""Furniture Layering: every site in the B200 Virtual Families 2 executable (core variant) that vf2layers_b200.dll
uses.

The owner (2026-12-07): "and allow layering of furniture in vf2!!! (i want to be able to show things above/below other
furniture!!!)" and "both these patches default on in owners defaults and defaults".

How the stock game orders what it draws (each step traced in the core executable; tests/test_b200_furniture_layering.py
runs the game's own code):
* CFurnitureManager holds up to 200h records of 40h bytes at +1008h (the count at +1004h): +0 the item
  (EInventoryItem), +4 its id (a counter; LoadState gives record i the id i + 1), +0Ch flags (bit 0: in the world),
  +10h the orientation (0..3), +14h x, +18h y.
* CFurnitureManager::Draw(bool), once per frame, adds every piece in view to the scene with
  CSceneManager::AddElement(9, index, priority, y) (+0C2h): the priority is the piece's sFurnitureInfo +10h
  (LookupFurnitureInfo), or 6 for the selected piece while it is not in the hand. AddElement keeps the key
  (priority << 16) + y, and CSceneManager::EndScene sorts every element of the frame (family members, pets, the ball,
  furniture) by that key with a stable insertion sort and draws them in that order: a larger key is drawn later, in
  front. So the game always draws the piece standing lower on the screen in front, and a piece of a higher priority
  (a table over a rug) in front of any of a lower one.

What the DLL does (started by vf2outfits_b200.dll, which the executable's loader starts while Fix Vanilla Game Bugs
is on; the patcher ships it only with the Furniture Layering setting on): the AddElement call at +0C2h goes to a small
stub that adds the piece's own layer step to that key (no step: the game's own key, unchanged). While a piece is in
the hand (+9014h, +9010h) or selected (+9015h, +900Ch), Page Up puts it in front of the next piece it overlaps, Page
Down behind the next one, Home in front of all it overlaps, End behind all, and Insert gives it back the game's own
order. "Overlaps" is the pieces' own pictures: the cell of the piece's picture (theGraphicsManager::GetImageGrid of
sFurnitureInfo +4, ldwImageGrid::GetCellRect of the orientation) where CFurnitureManager::Draw(int) puts it. The
game's own hint line (CDealerSay, the line Draw(int) uses for its own messages) says the keys when a piece is picked
up or selected and what a key did, in the game's font, and only while the game is not saying something of its own.

The steps are kept beside the save in "<save folder>\\Virtual Families 2 Patcher Data\\Furniture Layers\\<save
file>.dat" (theGameState's Load and Save vtable slots, chained like Scrollable Item Slots'): bound to the save file's
hash and size, and each record to the piece's place in the list, item, x, y and orientation. The save itself is not
changed, so it loads in the unpatched game, which draws every piece in its own order.

Like every B200 companion it holds NO game address: each pin is the exact bytes of the B200 link output (core variant)
with wildcards where a relocated field or a call/jmp rel32 displacement sits; the DLL finds every pin in the live image
exactly once and derives each address from where it was found. runtime/tools/gen_b200_layers_sites.py proves every
pin and derivation with capstone + pefile and renders the C header the DLL is built from.
"""
from __future__ import annotations

import b200_history_sites as H

IMAGE_BASE = H.IMAGE_BASE
PATCHER_FOLDER = H.PATCHER_FOLDER
DLL_NAME = "vf2layers_b200.dll"
STARTUP_EXPORT = "B200Layers_Startup"
STATUS_EXPORT = "B200Layers_Status"
STATUS_MAGIC = 0x594C3242               # 'B2LY'
SETTING = "furniture_layering"

SIDECAR_FOLDER = "Furniture Layers"     # its kind folder (native/common/save_layout.h VF2_KIND_FURNITURE_LAYERS)
SIDECAR_MAGIC = b"VF2LAYER"
SIDECAR_GAME_TAG = b"VF2B200\0"
SIDECAR_VERSION = 1
SIDECAR_HEADER = 40                     # magic, version, tag, size, save hash (8), save size, count
SIDECAR_RECORD = 24                     # list place, item, x, y, orientation, step

# CFurnitureManager (each an operand of the pinned code; the prover's cross-checks).
FM_COUNT = 0x1004
FM_RECORDS = 0x1008
FM_RECORD_SIZE = 0x40
FM_MAX_RECORDS = 0x200
REC_ITEM = 0x00
REC_ID = 0x04
REC_FLAGS = 0x0C                        # bit 0: in the world
REC_ORIENTATION = 0x10
REC_X = 0x14
REC_Y = 0x18
FM_NEXT_ID = 0x9008                     # the next piece's id (AddToWorld; LoadState sets it to the count + 1): it
#                                         only grows within a family, so a smaller one is a new family
FM_SELECTED = 0x900C                    # the selected piece (-1: none)
FM_HELD = 0x9010                        # the piece in the hand (-1: none)
FM_HOLDING = 0x9014                     # a byte: a piece is in the hand
FM_SELECT_MODE = 0x9015                 # a byte: a piece is selected
INFO_IMAGE = 0x04                       # sFurnitureInfo: its EImage
INFO_PRIORITY = 0x10                    # its EScenePriority
INFO_FMAP_COUNT = 0x58                  # 0: no content blocks
INFO_BLOCKS = 0x5C                      # sContentBlock * per orientation
ORIENTATIONS = 4
GRID = 8                                # Draw(int): a piece with a block is drawn at x - 8 + (block x mod 8)
SELECTED_PRIORITY = 6                   # Draw(bool): the selected piece, not in the hand
FURNITURE_ELEMENT = 9                   # ESceneElement of a piece of furniture
KEY_SHIFT = 16                          # AddElement: key = (priority << 16) + y
SCENE_MAX_ELEMENTS = 0x400
SAY_LINE_BYTES = 0xFF                   # CDealerSay: the line (copied with at most 0FFh bytes), then the timer
SAY_TIMER = 0x100                       # the second the line goes away (GetSecondsFromGameStart + 5)
SAY_SECONDS = 5
GS_LOAD_VSLOT = 0x34                    # theGameState vtable slot 13
GS_SAVE_VSLOT = 0x38                    # theGameState vtable slot 14
LDW_PATH_VSLOT = 0x0C                   # theGameState vtable +0Ch: MakeGameStatePath(slot)
SAVE_BACKUP_OFFSET = 0x14               # ldwGameState::Save keeps the previous save at slot + 20
STEP_LIMIT = 0x40000                    # a step never moves a key further than this

# The keys (virtual-key codes): the owner may change them.
KEY_FORWARD = 0x21                      # Page Up
KEY_BACKWARD = 0x22                     # Page Down
KEY_FRONT = 0x24                        # Home
KEY_BACK = 0x23                         # End
KEY_RESET = 0x2D                        # Insert

SEARCH = H.SEARCH
Pin = H.Pin
KIDS_HOOKED = H.KIDS_HOOKED

PINS = [
    Pin("fm_draw_list", 0x4658F0, (
        "558BEC51568BF15733FF39BE041000000F8EC2000000538D9E141000000F1F00FF73F48BCEE8761D000084C0740A837B"
        "14FF0F858F0000008B430C8B0B2B05ECC0B60083E101741680BE7890000000742739BE10900000751F83F8567F1A80BE"
        "7890000000741739BE10900000750F85C9750B83F8567E06C645FF01EB04C645FF00FF73F4E89622000083C404807DFF"
        "00743480BE1590000000741739BE0C900000750F39BE109000007407B806000000EB038B4010FF730CB950706F005057"
        "6A09E8F94902004783C3403BBE041000000F8C49FFFFFF5B83BE28900000FF7416FFB634900000B950706F006A056AFF"
        "6A09E8C94902005F5E8BE55DC20400"
    ), SEARCH, "Whole CFurnitureManager::Draw(bool) thiscall, ret 4: esi = the manager, edi = the record's index, "
               "ebx = record + 0Ch; each piece but a pet in a pen (IsPet, +25h) that is in view: priority = "
               "LookupFurnitureInfo(item) +10h (+85h), or 6 while it is the selected piece and not the one in the "
               "hand; then SceneManager.AddElement(9, index, priority, y) (+0C2h). The piece being bought (+9028h) "
               "is added last at priority 5 (+0F2h)."),
    Pin("fm_is_legal", 0x467530, (
        "558BEC83EC1453568BF1578B8610900000C686219000000083F8FF0F84FF000000C1E0068B8C30081000008D8153FEFF"
        "FF3D840100000F87E400000051E89E06000083C4048945FCFF7004E8503A03008BC8E8493C03008D4DEC0F57C0516A00"
        "8BC80F1145ECE8B56101008B45F42B45EC8B5D0C8B7D08992BC28BC88B45F82B45F0992BC2D1F9D1F803CF03C383F87E"
        "0F8C8A0000005051B9384F5600E8EE08000084C07412C68621900000015F5EB0015B8BE55DC208008B4DFC8379580074"
        "EC8BC7250700008079054883C8F8402BF88BC3897D08250700008079054883C8F8402BD88B8610900000C1E006895D0C"
        "8B84301810000085C0780583F8047C0233C08B44815C85C074A3505357B984FA6500E8D99BFEFF5F5E5B8BE55DC20800"
        "5F5E32C05B8BE55DC20800"
    ), SEARCH, "Whole CFurnitureManager::IsLegalSpot(ldwPoint) thiscall, ret 8 (the furniture count at +32h differs "
               "between builds: a wildcard): LookupFurnitureInfo (+3Dh), theGraphicsManager::Get (+4Bh), "
               "GetImageGrid(info +4) (+52h), ldwImageGrid::GetCellRect(0, rect) (+66h).",
        wild=((0x32, 4),)),
    Pin("fm_draw_item_head", 0x465430, (
        "558BEC8B450883EC20538BD983F8FF0F858D000000FFB328900000E8C027000083C404FF7004E8755B03008BC8E86E5D"
        "030051C704240000803FB950706F00FFB32C900000FFB334900000FFB33090000050E819500200838330900000088BCB"
        "83833490000008FFB328900000E8EE21000081BB34900000000800007E0AC78328900000FFFFFFFF0FB6C0B9C0FB6500"
        "6AFF83C01F50E8F5DEFEFF5B8BE55DC20400"
    ), SEARCH, "CFurnitureManager::Draw(int) thiscall, ret 4, its first part (the piece being bought, index -1): "
               "LookupFurnitureInfo (+1Bh), theGraphicsManager::Get (+26h), GetImageGrid (+2Dh), then the game's "
               "own hint line: DealerSay.Say(1Fh + IsPet, -1) (ecx +8Ch, the call +96h)."),
    Pin("ds_say_line", 0x4533C0, (
        "558BEC568BF1E8D5530500FF75088BC8E86B5505008B4D0C85C9791168FF0000005056E85844080083C40CEB15515068"
        "10574F0068FF00000056E831CCFFFF83C414E8196204008BC8E82224020083C0058986000100005E5DC20800"
    ), SEARCH, "Whole CDealerSay::Say(StringId, int) thiscall, ret 8: GetString(id); a negative int: strncpy(this, "
               "line, 0FFh); the timer +100h = theGameState::Get() (+42h)->GetSecondsFromGameStart() (+49h) + 5."),
    Pin("gs_ctor", 0x4993B0, (
        "558BEC6AFF68C82B4F0064A100000000505156A100C6590033C5508D45F464A3000000008BF18975F08D4E08E8BFFEFF"
        "FF8BCEE808C1FDFFC70654C54F00B9E8C0B600C786D85C020000040000C786DC5C020000030000C686E05C020000"
        "C786C05C020000000000C786B85C020002000000C745FC00000000C705E8C0B600F4010000C705ECC0B600F4010000"
        "E87E4E0300B9E8C0B600E8F4500300C786C45C0200FFFFFFFFE8A5B1FDFF83C0788BCE8986E45C0200E8C50600006A00"
        "8BCEE84C09000084C075078BCEE8D10500008BC68B4DF464890D00000000595E8BE55DC3"
    ), SEARCH, "theGameState::theGameState(): stores the vtable (+3Ah) and loads the settings file directly, "
               "Load(0) (+0BFh)."),
    Pin("gs_load", 0x499DC0, (
        "558BECB8AC5B0200E823500300A100C6590033C58945FC53568B75088BD985F60F85A10000005668900000008D856CFF"
        "FFFF50E8B8BAFDFF84C00F849B050000578BFB8D83205B0200F7DF8DB56CFFFFFF68A8C54F001BFFB92400000023F86A"
        "00F3A568B0C54F00E8B3B8FDFF83C40C5F85C0741B5EC683295B020001B0015B8B4DFC33CDE8564D03008BE55DC20400"
        "68A8C54F006A0068C0C54F00E87FB8FDFF83C40C85C00F841B0500005EC683295B020000B0015B8B4DFC33CDE81F4D03"
        "008BE55DC204008D8D54A4FDFFE80EF4FFFF5668185B02008D8554A4FDFF8BCB50E80ABAFDFF84C0"
    ), SEARCH, "theGameState::Load(int slot), head: 0 = the settings file, 1..5 a family; ret 4.",
        skip=KIDS_HOOKED),
    Pin("gs_save", 0x49AA00, (
        "558BEC837D0800568BF175208BD68D86205B0200F7DA6A001BD2689000000023D052E8D9B5FDFF5E5DC204008D866801"
        "0000B9B8F4590050E8C373F6FF"
    ), SEARCH, "theGameState::Save(int slot), head: 0 = the settings file, 1..5 a family; ret 4.",
        skip=KIDS_HOOKED),
]

# Functions whose entry is a pin's first byte: name -> pin.
FUNCTIONS = {"SAY_LINE": "ds_say_line", "GS_LOAD": "gs_load", "GS_SAVE": "gs_save"}
# Functions found where the pinned code calls them: name -> ((pin, offset of the E8 byte), ...); every derivation of
# a name agrees (and agrees with FUNCTIONS).
CALL_TARGETS = {
    "ADD_ELEMENT": (("fm_draw_list", 0xC2), ("fm_draw_list", 0xF2)),
    "IS_PET": (("fm_draw_list", 0x25),),
    "LOOKUP_INFO": (("fm_draw_list", 0x85), ("fm_is_legal", 0x3D), ("fm_draw_item_head", 0x1B)),
    "GRAPHICS_GET": (("fm_is_legal", 0x4B), ("fm_draw_item_head", 0x26)),
    "GET_IMAGE_GRID": (("fm_is_legal", 0x52), ("fm_draw_item_head", 0x2D)),
    "GET_CELL_RECT": (("fm_is_legal", 0x66),),
    "SAY_LINE": (("fm_draw_item_head", 0x96),),
    "GS_GET": (("ds_say_line", 0x42),),
    "GET_SECONDS": (("ds_say_line", 0x49),),
    "GS_LOAD": (("gs_ctor", 0xBF),),
}
# Globals read from a relocated 32-bit field: name -> ((pin, offset of the field), ...).
GLOBALS = {
    "DEALER_SAY": (("fm_draw_item_head", 0x8C),),
    "GS_VTABLE": (("gs_ctor", 0x3A),),
}
# The calls the DLL retargets: name -> (pin, offset of the E8 byte, the function the stock call goes to).
CALL_HOOKS = {"CALL_ADD_ELEMENT": ("fm_draw_list", 0xC2, "ADD_ELEMENT")}
CALL_KINDS = {"CALL_ADD_ELEMENT": "layer"}
# Their values in the core variant (the prover checks the derivations give these).
CORE_VALUES = {
    "ADD_ELEMENT": 0x48A3B0, "IS_PET": 0x467690, "LOOKUP_INFO": 0x467C10, "GRAPHICS_GET": 0x49AFD0,
    "GET_IMAGE_GRID": 0x49B1D0, "GET_CELL_RECT": 0x47D750, "SAY_LINE": 0x4533C0, "GS_GET": 0x499620,
    "GET_SECONDS": 0x475830, "GS_LOAD": 0x499DC0, "GS_SAVE": 0x49AA00, "DEALER_SAY": 0x65FBC0,
    "GS_VTABLE": 0x4FC554,
}

ADDRESS_CONSTANTS = tuple(dict.fromkeys((*FUNCTIONS, *CALL_TARGETS, *GLOBALS, *CALL_HOOKS)))
CORE_ONLY_CONSTANTS = ("IMAGE_BASE", "KIDS_HOOKED")
