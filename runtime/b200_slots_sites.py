"""Scrollable Item Slots (like the Decorate tab): every site in the B200 Virtual Families 2 executable (core variant).

Single source of truth for every address the companion DLL vf2slots_b200.dll touches or relies on.

The owner (2026-12-04): "Add a scrollable items list (the item slots on the left) that acts like the vf2 decorate
tab!!! For both vf1 and 2", and on how many: "should have the same amount of slots as the decorate tab. Items are
remembered in a dll". And: "use dlls and outside files unless necessary!!!"

What the stock game has (every step proved by a pin below or by the prover's checks):

* the tool tray (the item places down the left of the play screen) is the global CToolTray ToolTray: nine places
  of (item, uses), 8 bytes each, at +0 .. +47h (count +74h = 9, a place's height +78h = 49h, its left +7Ch and top
  +80h, its click rectangle +8Ch .. +98h; the place in the hand +A0h, in hand +A4h, in use +A5h). Places 0 and 1
  hold the two fixed tools (Reset: items 1 and 2, uses -1), so only places 2 .. 8, seven places, hold what the
  player buys. CToolTray::GetAvailableSlot gives the first empty place from 2, or -1 when all seven are full;
  AddItem, PickupTool and IsSlotAvailable all ask it, and the store refuses a buy with the "tray full" line when
  IsSlotAvailable is false (the run `st_tray_checks`, string 6C3h; ItemInTray's "already in your tray" is 6C0h);
* the save keeps exactly those nine places (CToolTray::SaveState copies +0 .. +44h; LoadState makes an item < 0
  or >= E1h 0);
* the Decorate tab's tray is CFurnitureManager's storage, a drawer of cubes 106 (6Ah) pixels wide that scrolls
  under the mouse: CFurnitureManager::AddToStorage refuses an item once it holds 200h = 512 (`fm_storage_add`,
  checked by the prover, never searched by the DLL), a press on a cube's item picks it up and a press anywhere
  else on the drawer drags it (HandleMouseDown sets +9079h, HandleMouseMove adds the movement to the scroll
  position +9080h, kept between 0 and +908Ch), and an added item scrolls the drawer to it (CalcStorageScrolling).
  It has no arrows and the game reads no mouse wheel.

What the DLL does: the seven player places become a window onto a list of 512 places, kept by the DLL (the
Decorate tab's 512). The fixed tools never move. Scrolling (a press on an empty place dragged up or down, one
place per 49h pixels, as the Decorate drawer is dragged; and the mouse wheel over the tray, which the game itself
ignores, through SDL's own event watch) first writes the seven places back into the list, then fills them from
the new position; only while nothing is in the hand. When the seven places are full and the list has room,
AddItem and PickupTool get a place: the window first scrolls to the list's first free place (the Decorate tab
scrolls to an added item too). IsSlotAvailable says yes while the list has room, and ItemInTray sees the whole
list, so the store's two refusals count the whole list. CToolTray::Reset (a new family) empties the list.

The game's save keeps the nine places the tray shows, exactly as the stock game does, so the save loads in the
original game (the items scrolled out of sight are simply not there). The rest of the list is kept beside the
save: "<save folder>\\Virtual Families 2 Patcher Data\\Item Slots\\<save file>.dat", written after the game's save
and used after a load only when it describes the save just loaded, the same rules as the Outfit Pictures file.

Each pin is the exact bytes of the B200 link output (`Virtual Families 2 - B200.exe`, core variant, built by
work/patch_mobile_furniture_pack.py). The image is relocated and every matrix variant links to different
addresses, so the DLL holds no address: it searches the live image for each pinned run (relocated 32-bit fields
and call/jmp rel32 displacements are wildcards) and derives every address from where the runs were found.
runtime/tools/gen_b200_slots_sites.py proves every pin and derivation on the core variant with capstone + pefile
and renders the C header the DLL is built from.

vf2outfits_b200.dll (Fix Vanilla Game Bugs) starts this DLL when the file is beside it, before its own hooks.
Outfit Pictures keeps one picture per tray place; this DLL asks it for a place's picture before a scroll moves the
outfit out of sight and gives it back when the outfit comes back (its exports B200Outfits_PlacePicture and
B200Outfits_SetPlacePicture), so every outfit keeps its own picture. Both chain theGameState's Save and Load
vtable slots to whatever they hold.
"""
from __future__ import annotations

IMAGE_BASE = 0x400000
B200_EXE_NAME = "Virtual Families 2 - B200.exe"

PATCHER_FOLDER = "Virtual Families 2 Patcher Files"
DLL_NAME = "vf2slots_b200.dll"
STARTUP_EXPORT = "B200Slots_Startup"
STATUS_EXPORT = "B200Slots_Status"
STATUS_MAGIC = 0x534C3242               # 'B2LS'
OUTFITS_DLL_NAME = "vf2outfits_b200.dll"
# The file beside a save: <save folder>\Virtual Families 2 Patcher Data\Item Slots\<save file>.dat, or the save's own
# Save <S>\Data\Item Slots, where the one native router puts it (native/common/save_layout.h VF2_KIND_ITEM_SLOTS)
SIDECAR_FOLDER = "Item Slots"
SIDECAR_MAGIC = b"VF2SLOTS"
SIDECAR_GAME_TAG = b"VF2B200\0"
SIDECAR_VERSION = 1
SIDECAR_HEADER = 116                    # up to the records (see b200slots.cpp, "the sidecar")
SIDECAR_RECORD = 16                     # place, item, uses, picture

# Layout constants (each proved by an operand of the pinned code, see the prover's cross-checks).
TRAY_PLACES = 9                         # Reset sets the count +74h to 9; LoadState copies 9 places
TRAY_PLACE_SIZE = 8                     # (item, uses)
TRAY_COUNT = 0x74
TRAY_HEIGHT = 0x78                      # one place's height (49h)
TRAY_LEFT = 0x7C
TRAY_TOP = 0x80
TRAY_HIT_LEFT = 0x8C                    # the click rectangle HandleMouseDown / HandleMouseMove test
TRAY_HIT_TOP = 0x90
TRAY_HIT_RIGHT = 0x94
TRAY_HIT_BOTTOM = 0x98
TRAY_HELD = 0xA0                        # the place in the hand (-1: none)
TRAY_IN_HAND = 0xA4
TRAY_IN_USE = 0xA5
TRAY_FIRST_FREE = 2                     # places 0 and 1 hold the fixed tools: GetAvailableSlot starts at 2
TRAY_ITEM_LIMIT = 0xE1                  # LoadState keeps an item 0..E0h, anything else becomes 0
TRAY_PLACE_HEIGHT = 0x49                # Reset: +78h = 49h
WINDOW_PLACES = TRAY_PLACES - TRAY_FIRST_FREE      # 7: the places that scroll
LIST_PLACES = 0x200                     # the Decorate tab's storage: AddToStorage refuses at 200h (512)
MALE_OUTFIT = 0x49                      # ItemInTray asks for 49h when given a male store outfit 12h..14h
FEMALE_OUTFIT = 0x4A                    # and 4Ah for a female one 15h..17h
STORE_MALE_FIRST = 0x12
STORE_FEMALE_FIRST = 0x15
STORE_OUTFIT_SPAN = 2                   # 12h..14h, 15h..17h
PICTURE_LIMIT = 0x100                   # Outfit Pictures' body rows: a picture outside 0..FFh is never kept
SAVE_BACKUP_OFFSET = 0x14               # ldwGameState::Save keeps the previous save at slot + 20
LDW_PATH_VSLOT = 0x0C                   # theGameState vtable +0Ch: MakeGameStatePath(slot)
GS_LOAD_VSLOT = 0x34                    # theGameState vtable slot 13
GS_SAVE_VSLOT = 0x38                    # theGameState vtable slot 14
SDL_MOUSEWHEEL = 0x403                  # SDL 2.0.3: SDL_MouseWheelEvent {type, timestamp, windowID, which, x, y}
WHEEL_Y = 0x14                          # its y: positive is away from the player (scroll up)
DRAW_FRESH_MS = 500                     # a wheel turn counts only while the tray was drawn this recently


class Pin:
    """One exact run of the core executable.

    how:  "search"        found by searching the executable sections (must match exactly once);
          ("call", p, o)  the target of the call rel32 whose E8 byte is at offset o of pin p (then
                          byte-verified).
    skip: leading bytes that are wildcards because another companion DLL may have written its 5-byte
          jmp there (this DLL never writes them).
    """

    def __init__(self, name, va, hexbytes, how, note, skip=0):
        self.name = name
        self.va = va
        self.bytes = bytes.fromhex(hexbytes)
        self.how = how
        self.note = note
        self.skip = skip


SEARCH = "search"
KIDS_HOOKED = 5          # Up to 28 Children's entry jmp

PINS = [
    Pin("tt_add_item", 0x4AB330, (
        "558BEC568BF1E8850100008BC883F9FF750732C05E5DC208008B45088904CE8B450C8944CE04518BCEE822080000B001"
        "5E5DC20800"
    ), SEARCH,
        "CToolTray::AddItem(EInventoryItem, int uses): GetAvailableSlot (+6), then place = (item, uses), "
        "UpdateHintText(place) (+29h); returns al, ret 8. Every buy, island event and award that puts an item "
        "in the tray calls it."),
    Pin("tt_available", 0x4AB4C0, (
        "8B5174B8020000003BD07E0F0F1F4000833CC1007408403BC27CF583C8FFC3"
    ), ("call", "tt_add_item", 0x06),
        "CToolTray::GetAvailableSlot(): the first empty place from 2, else -1; thiscall, plain ret. Its only "
        "callers are AddItem, PickupTool and IsSlotAvailable."),
    Pin("tt_update_hint", 0x4ABB80, (
        "558BEC568BF1578B7D083BBEA0000000750980BEA40000000075268B04FE85C07E1F3DE10000007D1850E8F1FEFBFF83C4"
        "0450E8E8CBFFFF8BC8E881CDFFFF"
    ), ("call", "tt_add_item", 0x29),
        "CToolTray::UpdateHintText(int place) head: the place's hint from its item (0 < item < E1h); thiscall, "
        "ret 4."),
    Pin("tt_pickup_tool", 0x4AB960, (
        "558BEC568BF1E855FBFFFF83F8FF741B8B55088914C6C744C604010000008986A0000000C686A4000000015E5DC20400"
    ), SEARCH,
        "CToolTray::PickupTool(EInventoryItem): GetAvailableSlot (+6), then the item goes to that place with one "
        "use and straight into the hand (+A0h, +A4h)."),
    Pin("st_tray_checks", 0x48B982, (
        "83F8187C0583F8217E1950B900407000E819FF010084C0740AB8C0060000E9B2000000B900407000E8F1FE010084C00F85B2"
        "000000B8C3060000"
    ), SEARCH,
        "CScrollingStoreScene, the buy box of a tray item: ToolTray.ItemInTray(item) (+10h) -> the line 6C0h "
        "(already in the tray), then ToolTray.IsSlotAvailable() (+28h), false -> the line 6C3h (the tray is "
        "full)."),
    Pin("tt_item_in_tray", 0x4AB8B0, (
        "558BEC8B5508568BF18D42EE83F8027707BA49000000EB0E8D42EBB94A00000083F8020F46D18B4E7433C085C97E0B9039"
        "14C6740C403BC17CF632C05E5DC20400B0015E5DC20400"
    ), ("call", "st_tray_checks", 0x10),
        "CToolTray::ItemInTray(EInventoryItem): 12h..14h asks for 49h and 15h..17h for 4Ah, then any of the "
        "count (+74h) places holding it; thiscall, ret 4."),
    Pin("tt_is_available", 0x4AB8A0, (
        "E81BFCFFFF83F8FF0F95C0C3"
    ), ("call", "st_tray_checks", 0x28),
        "CToolTray::IsSlotAvailable(): GetAvailableSlot() (+0) != -1."),
    Pin("tt_draw", 0x4AB3B0, (
        "56578BF933F63977747E54530F1F400080BFA40000000074083BB7A000000074378B1CF785DB74308B4F788BC1992BC2"
        "0FAFCE8B577C6A00D1F86A00038F8000000003D06A0083C00603C1B9C0526800535052E878FAFBFF463B77747CB25B5F"
        "5EC3"
    ), SEARCH, "CToolTray::Draw(): every place but the one in the hand, at x = +7Ch + h/2, y = +80h + h*k + "
               "h/2 + 6 (h = +78h)."),
    Pin("ms_draw_tray", 0x49E120, (
        "8B45F42B45EC992BC2D1F80345EC50E8CCD401008B4B10E8B4E4FDFFB900407000E86AD200005F5E5B8BE55DC3"
    ), SEARCH, "theMainScene's draw, its end: ToolTray.Draw() (+21h), the tray's only draw."),
    Pin("tt_mouse_down", 0x4AB660, (
        "558BEC568BF18B4D083B8E8C0000000F8CBA0000003B8E940000000F8FAE0000008B450C3B86900000000F8C9F000000"
        "3B86980000000F8F9300000050518BCEE8EB020000833E01740DC70601000000C74604FFFFFFFF837E0801740EC74608"
        "02000000C7460CFFFFFFFF80BEA400000000742650FFB6A00000008BCEC686A400000000E827040000C786A0000000FF"
        "FFFFFFB0015E5DC20800833CC6007511C786A0000000FFFFFFFF32C05E5DC20800508BCE8986A000000066C786A40000"
        "000100E858040000B0015E5DC2080080BEA40000000074D2C686A500000001B0015E5DC20800"
    ), ("call", "ms_mouse_down", 0x1E),
        "CToolTray::HandleMouseDown(ldwPoint): inside +8Ch..+98h, the place under the point: an empty one "
        "returns false (nothing in the hand), one with an item goes into the hand."),
    Pin("ms_mouse_down", 0x49EF05, (
        "C646560051FF750CFF750856E8AAB6010083C40C5984C07405E939000000E838C7000084C00F846D0D0000B9906F7000E8"
        "167C0200B900407000E8FCC60000"
    ), SEARCH,
        "theMainScene::HandleMouseDown: ToolTray.HandleMouseDown(point) (+1Eh, ecx = the tray); true and "
        "nothing in the hand -> the world stops scrolling and the click is taken."),
    Pin("tt_mouse_move", 0x4AB750, (
        "558BEC8B45083B818C0000007C213B81940000007F198B450C3B81900000007C0E3B81980000007F06B0015DC2080032C0"
        "5DC20800"
    ), ("call", "ms_mouse_move", 0x16),
        "CToolTray::HandleMouseMove(ldwPoint): true inside +8Ch..+98h; thiscall, ret 8."),
    Pin("ms_mouse_move", 0x4A007F, (
        "38465D752F837E60FF7529FF750CB900407000FF7508E8B6B6000084C07415B9E8C0B600"
    ), SEARCH, "theMainScene::HandleMouseMove: ToolTray.HandleMouseMove(point) (+16h)."),
    Pin("tt_mouse_up", 0x4AB790, (
        "558BEC53568BF1578BBEA0000000C6869C0000000083FFFF0F84DA00000080BEA50000000074105FC686A500000000B0"
        "015E5B5DC2080080BEA4000000000F84B40000008B45088B5D0C3B467C7C593B86840000007F513B9E800000007C493B"
        "9E880000007F415350E8920100003BC77506833CFE03752753FF75088BCE66C786A40000000000E87401000050578BCE"
        "E8EB020000C786A0000000FFFFFFFF5F5EB0015B5DC20800833CFE03754A5350B958AA5D00E8F6B2F5FF8B86A0000000"
        "8BCEC686A400000000C704C600000000FFB6A0000000E815030000B9E8C0B600C786A0000000FFFFFFFFE8C12C02005F"
        "5EB0015B5DC208005F5E32C05B5DC20800"
    ), ("call", "ms_mouse_up", 0x0F),
        "CToolTray::HandleMouseUp(ldwPoint): nothing in the hand -> false."),
    Pin("ms_mouse_up", 0x4A0A46, (
        "C6465C00FF750CB900407000FF7508E836AD000084C07582B900407000E8B8AB0000"
    ), SEARCH, "theMainScene::HandleMouseUp: ToolTray.HandleMouseUp(point) (+0Fh)."),
    Pin("tt_reset", 0x4AB9B0, (
        "568BF157C7467849000000C7467409000000C7467C00000000C7868400000049000000E848DCFEFF33C9BA070000003888"
        "E05C02008B46740F45CA0FAF4678898E8000000003C133FF8986880000000F10467C0F11868C000000C7868C000000000"
        "00000578BCEC704FE00000000E85D0100004783FF097CEB6A016A048BCEC70601000000C74604FFFFFFFFC74608020000"
        "00C7460CFFFFFFFFE8E1F8FFFF5FC6869C00000000C786A0000000FFFFFFFF66C786A400000000005EC3"
    ), ("call", "gs_init_reset", 0x57),
        "CToolTray::Reset(): 9 places of 49h, the two fixed tools (1 and 2, uses -1) in places 0 and 1, item 4 "
        "with one use added, nothing in the hand."),
    Pin("gs_init_reset", 0x4997B1, (
        "6A00B910986700C786B8E3000000000000E819B7FCFFB9A8986700E82FE9FCFFB9C82F6800E885F1FCFFB9C0526800E84B29"
        "FDFFB98C656800E8F184FEFFB9A8A46F00E8573CFFFFB978E26F00E86D62FFFFB900407000E8A3210100"
    ), SEARCH, "theGameState's new-family reset, its end: InventoryManager.Reset, ... , ToolTray.Reset() (+57h)."),
    Pin("ms_new_reset", 0x49C804, (
        "FFB70C0100008BCFE85F24FEFF8B8F0C01000068E0534F00E8DF3AFEFFB900407000E885F10000"
    ), SEARCH, "theMainScene's new-game set-up: the title text, then ToolTray.Reset() (+22h)."),
    Pin("tt_load_state", 0x4AB900, (
        "558BEC51535657894DFCE8A10000008B4DFC33FF8B5D088BF12BD90F1F4400008B043389068B4433048946048B0685C0"
        "78073DE10000007C06C7060000000057E83B0200008B4DFC4783C60883FF097CCF5F5EB0015B8BE55DC20400"
    ), SEARCH,
        "CToolTray::LoadState(SSaveState const &): Reset (+0Ah), then the 9 places' (item, uses) copied, an item "
        "< 0 or >= E1h made 0."),
    Pin("gs_ctor", 0x4993B0, (
        "558BEC6AFF68C82B4F0064A100000000505156A100C6590033C5508D45F464A3000000008BF18975F08D4E08E8BFFEFF"
        "FF8BCEE808C1FDFFC70654C54F00B9E8C0B600C786D85C020000040000C786DC5C020000030000C686E05C020000"
        "C786C05C020000000000C786B85C020002000000C745FC00000000C705E8C0B600F4010000C705ECC0B600F4010000"
        "E87E4E0300B9E8C0B600E8F4500300C786C45C0200FFFFFFFFE8A5B1FDFF83C0788BCE8986E45C0200E8C50600006A00"
        "8BCEE84C09000084C075078BCEE8D10500008BC68B4DF464890D00000000595E8BE55DC3"
    ), SEARCH, "theGameState::theGameState(): stores the vtable (+3Ah) and loads the settings file "
               "directly, Load(0) (+BFh)."),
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

# Function entries the DLL calls or relies on: name -> pin (the entry is the pin's first byte).
FUNCTIONS = {
    "TT_ADD_ITEM": "tt_add_item",
    "TT_AVAILABLE": "tt_available",
    "TT_UPDATE_HINT": "tt_update_hint",
    "TT_PICKUP_TOOL": "tt_pickup_tool",
    "TT_ITEM_IN_TRAY": "tt_item_in_tray",
    "TT_IS_AVAILABLE": "tt_is_available",
    "TT_DRAW": "tt_draw",
    "TT_MOUSE_DOWN": "tt_mouse_down",
    "TT_MOUSE_MOVE": "tt_mouse_move",
    "TT_MOUSE_UP": "tt_mouse_up",
    "TT_RESET": "tt_reset",
    "TT_LOAD_STATE": "tt_load_state",
    "GS_LOAD": "gs_load",
    "GS_SAVE": "gs_save",
}

# Globals read from a relocated 32-bit field of a pin: name -> (pin, offset of the field).
GLOBALS = {
    "TOOL_TRAY": ("st_tray_checks", 0x0C),
    "GS_VTABLE": ("gs_ctor", 0x3A),
}
# Every other place the same globals appear (the prover and the DLL check each one agrees).
GLOBAL_ALSO = {
    "TOOL_TRAY": (("st_tray_checks", 0x24), ("ms_draw_tray", 0x1D), ("ms_mouse_down", 0x36),
                  ("ms_mouse_move", 0x0F), ("ms_mouse_up", 0x08), ("ms_mouse_up", 0x19), ("gs_init_reset", 0x53),
                  ("ms_new_reset", 0x1E)),
}
# Core-variant values (evidence, checked by the prover; never given to the DLL).
CORE_VALUES = {
    "TOOL_TRAY": 0x704000,
    "GS_VTABLE": 0x4FC554,
}
CORE_MAKE_GAME_STATE_PATH = 0x475B40

# The calls the DLL retargets: name -> (pin, offset of the E8 byte, the function it must call).
CALL_HOOKS = {
    "CALL_ADD_AVAILABLE": ("tt_add_item", 0x06, "TT_AVAILABLE"),
    "CALL_PICKUP_AVAILABLE": ("tt_pickup_tool", 0x06, "TT_AVAILABLE"),
    "CALL_IS_AVAILABLE": ("tt_is_available", 0x00, "TT_AVAILABLE"),
    "CALL_ITEM_IN_TRAY": ("st_tray_checks", 0x10, "TT_ITEM_IN_TRAY"),
    "CALL_DRAW": ("ms_draw_tray", 0x21, "TT_DRAW"),
    "CALL_MOUSE_DOWN": ("ms_mouse_down", 0x1E, "TT_MOUSE_DOWN"),
    "CALL_MOUSE_MOVE": ("ms_mouse_move", 0x16, "TT_MOUSE_MOVE"),
    "CALL_MOUSE_UP": ("ms_mouse_up", 0x0F, "TT_MOUSE_UP"),
    "CALL_RESET_NEW_FAMILY": ("gs_init_reset", 0x57, "TT_RESET"),
    "CALL_RESET_NEW_GAME": ("ms_new_reset", 0x22, "TT_RESET"),
}
# Other calls the DLL relies on (checked, never written): (pin, offset, function).
CALLS = (
    ("tt_add_item", 0x29, "TT_UPDATE_HINT"),
    ("tt_load_state", 0x0A, "TT_RESET"),
    ("gs_ctor", 0xBF, "GS_LOAD"),
)
# The only callers of these functions anywhere in the code (the prover counts every call rel32): nothing else
# asks for a free place, draws the tray, gives it the mouse or resets it.
ONLY_CALLERS = {
    "TT_AVAILABLE": ("CALL_ADD_AVAILABLE", "CALL_PICKUP_AVAILABLE", "CALL_IS_AVAILABLE"),
    "TT_DRAW": ("CALL_DRAW",),
    "TT_MOUSE_DOWN": ("CALL_MOUSE_DOWN",),
    "TT_MOUSE_MOVE": ("CALL_MOUSE_MOVE",),
    "TT_MOUSE_UP": ("CALL_MOUSE_UP",),
    "TT_ITEM_IN_TRAY": ("CALL_ITEM_IN_TRAY",),
}
# TT_RESET's callers: the two new-game ones the DLL hooks, and LoadState's own (a load: the DLL's Load hook
# empties the list before it and fills it after).
RESET_CALLERS = ("CALL_RESET_NEW_FAMILY", "CALL_RESET_NEW_GAME")

# The Decorate tab's capacity (proved by the prover on the core variant; the DLL never searches for it):
# CFurnitureManager::AddToStorage's head, `cmp dword ptr [esi+1004h], 200h; jge refuse`.
STORAGE_ADD_HEAD = "558BEC568BF181BE04100000000200000F8D"
STORAGE_COUNT_FIELD = 0x1004

# Address constants the DLL derives (enum order of the header): functions, globals, then call sites.
ADDRESS_CONSTANTS = tuple(FUNCTIONS) + tuple(GLOBALS) + tuple(CALL_HOOKS)
# Values that only exist for the core variant.
CORE_ONLY_CONSTANTS = ("IMAGE_BASE", "CORE_MAKE_GAME_STATE_PATH", "KIDS_HOOKED", "STORAGE_COUNT_FIELD")
