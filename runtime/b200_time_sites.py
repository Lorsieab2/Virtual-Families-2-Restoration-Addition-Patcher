"""Time Controls sites in the B200 Virtual Families 2 executable (core variant).

Single source of truth for every address the B200 Time Controls companion DLL
(vf2time_b200.dll) touches or relies on. Every entry pins the exact bytes of
the B200 link output (`Virtual Families 2 - B200.exe`, built by
work/patch_mobile_furniture_pack.py, core variant), so the DLL, the generator
and the tests all refuse an executable that is not byte-for-byte that build at
these places.

THE B200 IMAGE IS RELOCATED AND EVERY VARIANT DIFFERS. Its DllCharacteristics are
0x8140 (DYNAMICBASE set) and it has a .reloc section, so Windows may load it
away from 0x400000, and each of the 32 matrix variants links to different
addresses. The DLL therefore holds no address: it searches the live image for
each pinned run (relocated fields and call/jmp displacements are wildcards)
and derives every address from where the runs were found (see
ADDRESS_CONSTANTS). tools/gen_b200_time_sites.py proves the derivation on the
core variant and on every other executable it is given.

Each address was located structurally and is re-proved by
runtime/tools/gen_b200_time_sites.py, which decodes each pinned run with
capstone and reads the executable with pefile. The reasoning is in
docs/b200-time-controls-pins.md (layout) and the notes next to each pin.
"""
from __future__ import annotations

IMAGE_BASE = 0x400000
B200_EXE_NAME = "Virtual Families 2 - B200.exe"

PATCHER_FOLDER = "Virtual Families 2 Patcher Files"
DLL_NAME = "vf2time_b200.dll"
INI_NAME = "vf2time.ini"
INI_KEY = "TimeControls"


class Pin:
    """One exact run of the executable.

    kind: "context"  whole instructions of the core variant (proves an assumption)
          "data"     exact bytes only
    The bytes are the core variant's. A relocated 32-bit field and the 32-bit
    displacement of every call / jmp rel32 are wildcards when the DLL looks for
    the run in another variant (their values differ per variant and per load).
    """

    def __init__(self, name, va, hexbytes, kind, note):
        self.name = name
        self.va = va
        self.bytes = bytes.fromhex(hexbytes)
        self.kind = kind
        self.note = note


# --------------------------------------------------------------------------
# The new button. Layout decision: docs/b200-time-controls-pins.md section 4-5.
# The dialog is 0x280 x 0x1F2. Done is centred at y = 0x1F2 - 0x1E - height,
# Evict is at x = 0x1D2, the same y; Time Controls goes at x = 0x1E (30), the
# same y, id 9 (2, 3, 4 and the check boxes 5..8 are taken).
# --------------------------------------------------------------------------
OPTIONS_DIALOG_VTABLE = 0x5006D8
OPTIONS_CTOR_LAST_CALL = 0x4A621B       # call ldwCheckBox::SetChecked(bool): the constructor's last call
CONTROL_SET_CHECKED = 0x47EA50          # thiscall, ret 4
OPTIONS_HANDLE_MESSAGE = 0x4A6940       # theOptionsDialog::HandleMessage(int, long) thiscall, ret 8
OPTIONS_SLOT_HANDLE_MESSAGE = OPTIONS_DIALOG_VTABLE + 3 * 4   # 0x5006E4
# The Settings window's Pause Game row (owner, 2026-12-07: "why is the pause button blank when i change time
# controls"). Its Draw (vtable slot 13) draws the row's two boxes only for the speed field's two stock values:
# >= 999 (paused) or exactly 10 (normal); any Time Controls speed (20, 5, 2, 1) drew neither box. Its mouse handler
# (vtable slot 1) pauses with SetSpeed(999) and += 999 (the speed to come back to rides along, as the Space key does),
# but No resumes with SetSpeed(10) and field = 10, dropping a Time Controls speed.
OPTIONS_DRAW = 0x4A6290                 # theOptionsDialog::Draw() thiscall, plain ret
OPTIONS_SLOT_DRAW = OPTIONS_DIALOG_VTABLE + 13 * 4   # 0x50070C
OPTIONS_MOUSE = 0x4A6B60                # theOptionsDialog mouse handler (3 arguments) thiscall, ret 0Ch
OPTIONS_SLOT_MOUSE = OPTIONS_DIALOG_VTABLE + 1 * 4   # 0x5006DC
OPTIONS_GAME_STATE_FIELD = 0x80         # [this+80h] = theGameState
OPTIONS_DONE_BUTTON_FIELD = 0xD4        # [this+0D4h] = the Done button
OPTIONS_STRING_MANAGER_FIELD = 0xB4     # [this+0B4h] = theStringManager
SCENE_TOP_FIELD = 0x18                  # ldwScene rect: left 14h, top 18h, right 1Ch, bottom 20h
SCENE_BOTTOM_FIELD = 0x20
CONTROL_HEIGHT_VOFFSET = 0x10           # ldwControl virtual: height (width is 0Ch)
OPTIONS_TIME_X = 0x1E                   # 30
OPTIONS_BUTTON_BOTTOM_MARGIN = 0x1E
OPTIONS_BUTTON_IMAGE = 0x128            # the art Done and Evict use
OPTIONS_TEXT_COLOUR = 0x58BEAC          # the colour the dialog labels its buttons with
TIME_BUTTON_ID = 9
MESSAGE_BUTTON_CLICKED = 8
GET_EVICT_FONT = 0x4A8850               # theStringManager: push 2; call GetFont -- Evict's font (thiscall)
GAME_NEW = 0x4CE840                     # operator new, cdecl
GRAPHICS_GET = 0x49AFD0                 # theGraphicsManager::Get()
GRAPHICS_GET_IMAGE_GRID = 0x49B1D0      # (EImage) thiscall, ret 4
BUTTON_CTOR = 0x472D70                  # ldwButton(id, grid, ldwPoint, scene, bool) thiscall, ret 18h
BUTTON_SET_TEXT = 0x4736C0              # ldwButton::SetText(text, c1, c2, c3, font) thiscall, ret 14h
SCENE_ADD_CONTROL = 0x47EC70            # ldwScene::AddControl(ctrl) thiscall, ret 4

# Game time and aging.
GAME_TIME = 0x683038
SET_SPEED = 0x468B80                    # CGameTime::SetSpeed(int) thiscall, ret 4
GAME_STATE_INSTANCE_PTR = 0x685A88      # theGameState::Get() singleton pointer
GAME_STATE_SPEED_FIELD = 0x25B18
PAUSED_OFFSET = 999
SPEED_NORMAL = 10
SPEED_SLOW = 20
SPEED_FAST = 5
SPEED_5X = 2
SPEED_10X = 1
TICKS_PER_YEAR = 20
VILLAGER_MANAGER = 0x706F90
VILLAGER_ARRAY_OFFSET = 0x1CC70
VILLAGER_STRIDE = 0x1CC0C
VILLAGER_AGE_OFFSET = 0x6A54
VILLAGER_ACTIVE_OFFSET = 0x1BB84
VILLAGER_LEFT_HOME_OFFSET = 0x1BB88
VILLAGER_HEALTH_OFFSET = 0x6B00
INCREMENT_AGE = 0x4C4080                # CVillagerBio::IncrementAge(int) thiscall, ret 4
TIMEFLOW_INCREMENT_AGE_CALL = 0x4C4DEF  # call IncrementAge inside AllVillagersTimeflowUpkeep

# The Time Warp's price (owner decision 2026-11-01): the button costs what the store's own Time Warp costs.
# The DLL reads the price from the game at the moment of the click: CInventoryManager::GetPrice (thiscall,
# one int, ret 4) on the inventory manager, for the store item TIME_WARP_ITEM, exactly as the store's
# CalcPrice does. It spends it the way the store's purchase does: the money wrapper (thiscall on CMoney,
# float amount, bool, ret 8) with the negated price and false. The balance is CMoney's double at +0.
TIME_WARP_ITEM = 0x112                  # Special Upgrades: Time Warp (HandleUpgrade case: start time -3,660 x s)
INVENTORY_MANAGER = 0x6852C0            # the CInventoryManager static (CalcPrice: mov ecx, it; call GetPrice)
GET_PRICE = 0x46B9F0                    # CInventoryManager::GetPrice(int item) thiscall, ret 4
MONEY = 0x68658C                        # the CMoney static; +0 is the balance, a double
MONEY_SPEND = 0x4B85E0                  # the store's money call: CMoney::Adjust(float, bool) + the money goals
MONEY_ADJUST = 0x4818B0                 # CMoney::Adjust(float amount, bool) thiscall: [this] += amount
# The Time Warp is charged what CalcPrice gives (the store's own price, after the price cheats and 0.1-10x Prices:
# every variant's CalcPrice ends in VF2ApplyPriceMultiplier), asked with a scene whose sale field (+0D4h) is 0, so the
# Settings window, which is not the store, never gets the store's half-price tab.
CALC_PRICE = 0x48ACB0                   # CScrollingStoreScene::CalcPrice(int item, bool *) thiscall, ret 8
CALC_PRICE_SCENE_FIELD = 0xD4           # the one field of its scene CalcPrice reads: the category (3 = sale, half)
CALC_PRICE_SCENE_BYTES = 0xD8           # the DLL's all-zero scene: up to and including that field
# Core-only evidence that TIME_WARP_ITEM is the Time Warp and what the store charges for it (never given
# to the DLL: it reads the price live).
ITEM_INFO_TABLE = 0x56FE70              # 24h-byte rows: id, owned flag, uses, price, lock, ...
STORE_TIME_WARP_PRICE = 2000
HANDLE_UPGRADE_INDEX = 0x48CBC0         # HandleUpgrade: byte index per item - E1h, then the jump table
HANDLE_UPGRADE_TABLE = 0x48CB70
FIRST_UPGRADE_ITEM = 0xE1
TIME_WARP_CASE = 0x48C79D               # HandleUpgrade's Time Warp case

# Choose Time Skip Amount holds its steps while one of the game's own dialogs is up (read, never written).
# ldwDialog::DoModal(scene, flag) makes the dialog modal in ldwEventManager (ldwEventManager::Get, then SetModal)
# when the flag is 0, which every DoModal call in the game passes but the tutorial tip's. The manager's subscriber
# list: [[manager]] is the first node; a node is {handler +0, flags +4, modal byte +8, next +0Ch}; SetActive(true)
# subscribes a scene or dialog (handler = it), SetActive(false) frees its node. theMainScene is subscribed while it is
# the scene being played (the store and the other screens are scenes of their own). The tutorial tip, the one dialog
# run with the flag 1 (the game runs behind it), marks itself showing in CTutorialTip +710h.
EVENT_MANAGER_PTR = 0x685A74            # ldwEventManager::Get()'s singleton pointer
EVENT_NODE_MODAL = 0x8
EVENT_NODE_NEXT = 0xC
MAIN_SCENE_VTABLE = 0x500534            # theMainScene's vtable (its constructor stores it)
MAIN_SCENE_RTTI = (0x55BFE0, 0x59F2E4)  # its CompleteObjectLocator and TypeDescriptor (core only, proved)
TUTORIAL_TIP = 0x7040B0                 # the CTutorialTip static
TUTORIAL_TIP_SHOWING = 0x710            # its "a tip is up" byte: 1 before its DoModal(scene, 1), 0 after
DO_MODAL = 0x4737C0                     # ldwDialog::DoModal(ldwScene *, bool) (core only, proved)
EVENT_MANAGER_GET = 0x4744D0            # (core only, proved)
EVENT_MANAGER_SET_MODAL = 0x4748E0      # (core only, proved)
TUTORIAL_TIP_SHOWING_GET = 0x4ABF20     # (core only, proved)

GAME_STATE_VTABLE = 0x4FC554
GAME_STATE_SLOT_LOAD = 0x4FC588         # vtable slot 13: Load(int slot)
GAME_STATE_SLOT_SAVE = 0x4FC58C         # vtable slot 14: Save(int slot)
GAME_STATE_LOAD = 0x499DC0              # thiscall, ret 4, bool
GAME_STATE_SAVE = 0x49AA00              # thiscall, ret 4
LDW_PATH_VSLOT = 0x0C                   # theGameState vtable +0Ch: MakeGameStatePath(slot) (the time skip's file)
CORE_MAKE_GAME_STATE_PATH = 0x475B40    # what that slot holds in the core variant (core only, proved)

# vtable -> (class name, CompleteObjectLocator, TypeDescriptor) in the CORE variant; the generator
# proves the RTTI chain of the vtables the replaced slots live in.
VTABLE_CLASSES = {
    OPTIONS_DIALOG_VTABLE: ("theOptionsDialog", 0x55C140, 0x59F33C),
    GAME_STATE_VTABLE: ("theGameState", 0x55BE04, 0x59F23C),
}

PINS = [
    Pin(
        "options_ctor_head", 0x4A5D28,
        "8BD9895DEC6A01E80CAAFDFFC703D8065000",
        "context",
        "theOptionsDialog constructor: mov ebx,ecx (ebx = the dialog for the whole constructor); the stock vtable 0x5006D8 is stored into it.",
    ),
    Pin(
        "options_ctor_ids", 0x4A5D5D,
        "C7437402000000C7437803000000C7437C04000000",
        "context",
        "The constructor sets the three button ids: Done [ebx+74h] = 2, [ebx+78h] = 3, Evict [ebx+7Ch] = 4.",
    ),
    Pin(
        "options_ctor_buttons", 0x4A5F32,
        "6A00536A006A0068280100008BCFE88B52FFFF50FF73748BCEE820CEFCFF8BC8EB0233C9898BD400"
        "00008B01C645FC00FF500C8B8BD40000008BF08B11FF521089450C8B431C2B43148B8BD400000099"
        "2BC28BF88BC6992BC2D1FF8B11D1F82BF88B43202B43182B450C83E81E5057FF52048B8BB4000000"
        "E8912800008B8BD400000050A1ACBE5800505050FF7508E8FAD6FCFFFFB3D40000008BCBE89D8CFD"
        "FF833D0830660000909090909090833D0C3066000290906A14E8508802008BF083C404897508C645"
        "FC0285F674318B4B202B4B182B4D0C6A005383E91E518B4DF068D20100006828010000E8AE51FFFF"
        "50FF737C8BCEE843CDFCFF8BF0EB0233F68B8BB4000000C645FC00E80E2800008B8BB400000050A1"
        "ACBE58005050506A10E8E8280000508BCEE860D6FCFF568BCBE8088CFDFF",
        "context",
        "The Done button (button ctor 0x472D70 with GetImageGrid(0x128), field [ebx+0D4h], width and height from its vtable slots 3 and 4, text colour [0x58BEAC], font, AddControl) and the Evict button built beside it: x = 1D2h, y = dialog height - Done height - 1Eh. The Time Controls button is built the same way.",
    ),
    Pin(
        "options_ctor_tail", 0x4A61F9,
        "568BCBC645FC00E86B8AFDFF8B83800000008BCE80B80A5B0200000F95C00FB6C050",
        "context",
        "The last check box (ids 5..8, id 8) is added and its state loaded; esi = that check box, ebx = the dialog; the next instruction is the SetChecked call the module retargets.",
    ),
    Pin(
        "options_ctor_exit", 0x4A6220,
        "833DC82F680000C74364000000000F94C08843618BC38B4DF464890D00000000595F5E5B8BE55DC2"
        "0800",
        "context",
        "After the last SetChecked call: two flag stores, eax = this, SEH unwind, ret 8. eax, ecx and edx are dead here.",
    ),
    Pin(
        "set_checked", 0x47EA50,
        "558BEC8B49108A45088841315DC20400",
        "context",
        "ldwCheckBox::SetChecked(bool): mov ecx,[ecx+10h]; mov [ecx+31h],al; ret 4. Only the call at 0x4A621B is retargeted, never the function.",
    ),
    Pin(
        "options_handle_head", 0x4A6940,
        "558BEC6AFF682B324F0064A1000000005081EC80000000A100C6590033C58945F05657508D45F464"
        "A3000000008BF1837D08080F85AE0100008B7D0C3B7E74751B",
        "context",
        "theOptionsDialog::HandleMessage(int message, long param) thiscall, ret 8: message 8 (button clicked) compared with [ebp+8], the id (param) in edi, then compared with the dialog's own button ids.",
    ),
    Pin(
        "options_draw_head", 0x4A6290,
        "568BF16A008B86800000008B8EB40000008A80295B02008886B9000000",
        "context",
        "theOptionsDialog::Draw() entry (vtable slot 13), thiscall, plain ret: esi = the dialog; [esi+80h] is "
        "theGameState, [esi+0B4h] theStringManager.",
    ),
    Pin(
        "options_draw_pause_boxes", 0x4A642F,
        "8B86800000008B80185B02003DE70300007C498B868C0000008B8EA8000000053B010000508B868400000005F000000050FFB69C"
        "000000E84536FDFF8B868C000000053B010000508B8684000000054801000050FFB698000000EB4C83F80A7552",
        "context",
        "Draw's Pause Game row: the speed field [[esi+80h]+25B18h] >= 999 draws the boxes as paused, == 10 as "
        "running (cmp eax, 0Ah; jne past both), and any other value draws neither box.",
    ),
    Pin(
        "options_mouse_head", 0x4A6B60,
        "558BEC81EC80000000538BD956578BBB8C0000008B83840000008D97F50000008D88F00000008955F48D9010010000894DF88DB0480100008955FC",
        "context",
        "theOptionsDialog's mouse handler (vtable slot 1), thiscall, ret 0Ch: ebx = the dialog; the check box "
        "rectangles are built from the dialog's left [ebx+84h] and top [ebx+8Ch].",
    ),
    Pin(
        "options_mouse_resume", 0x4A6E19,
        "6A0AB938306800E85B1DFCFF8B8380000000C780185B02000A000000",
        "context",
        "The mouse handler's Pause Game: No: CGameTime::SetSpeed(10) on GameTime, then the speed field = 10 "
        "(normal), whatever speed the game ran at before.",
    ),
    Pin(
        "button_ctor_head", 0x472D70,
        "558BEC6AFF689F1C4F0064A1000000005051535657A100C6590033C5508D45F464A3000000008BF9"
        "897DF08B5D0853E82C9C0000",
        "context",
        "ldwButton constructor head: this = ecx, the id [ebp+8].",
    ),
    Pin(
        "button_ctor_ret", 0x472ED6,
        "C21800",
        "context",
        "ldwButton constructor: ret 18h (id, image grid, ldwPoint by value, scene, bool).",
    ),
    Pin(
        "add_control_head", 0x47EC70,
        "558BEC515356576A088BF9E8C0FB0400",
        "context",
        "ldwScene::AddControl(control) head: thiscall, one argument.",
    ),
    Pin(
        "add_control_ret", 0x47ECBC,
        "C20400",
        "context",
        "ldwScene::AddControl: ret 4.",
    ),
    Pin(
        "image_grid", 0x49B1D0,
        "558BEC8B095DE905000000CCCCCCCCCC558BEC6AFF687D2C4F0064A100000000505657A100C65900"
        "33C5508D45F464A300000000FF7508E854FFFFFF8BF885FF0F8423010000837F08000F8419010000"
        "837F0C0075688B772885F6754C6A34E80C3603008BF083C404897508C745FC0000000085F6742D6A"
        "01FF77088BCEFF7704E88A23FEFFC70694804F008BC68977288B4DF464890D00000000595F5E8BE5"
        "5DC2040033F68977288BC68B4DF464890D00000000595F5E8BE55DC204008B472C85C00F858A0000"
        "008B77146A34E89D35030083C40489450885F6743DC745FC0100000085C07466FF770C8BC8FF7708"
        "FF7718FF7714FF7710FF7704E83F21FEFFFF472089472C8B4DF464890D00000000595F5E8BE55DC2"
        "0400C745FC0200000085C07429FF770C8BC8FF7708FF7704E8DB22FEFFFF472089472C8B4DF46489"
        "0D00000000595F5E8BE55DC2040033C089472CFF47208B4DF464890D00000000595F5E8BE55DC204"
        "0033C08B4DF464890D00000000595F5E8BE55DC20400",
        "context",
        "Whole GetImageGrid: the wrapper (mov ecx,[ecx]; jmp) and GetImageGrid(EImage) thiscall, every exit ret 4 (ecx = theGraphicsManager::Get()).",
    ),
    Pin(
        "set_text", 0x4736C0,
        "558BEC8B51108B4514FF7518FF750889426C8B51108B450C8942648B51108B4510894268E807FFFF"
        "FF5DC21400",
        "context",
        "ldwButton::SetText(text, c1, c2, c3, font) thiscall, ret 14h.",
    ),
    Pin(
        "graphics_get", 0x49AFD0,
        "558BEC6AFF685F1C4F0064A1000000005051A100C6590033C5508D45F464A300000000A1D0E66F00"
        "85C0753A6A08E83D38030083C4048945F0C745FC0000000085C0741B8BC8E805FCFFFFA3D0E66F00"
        "8B4DF464890D00000000598BE55DC333C0A3D0E66F008B4DF464890D00000000598BE55DC3",
        "context",
        "Whole theGraphicsManager::Get() (cdecl, no arguments, plain ret).",
    ),
    Pin(
        "get_font", 0x4A8820,
        "558BEC8B450883F8047D088B4481105DC204008B41105DC20400",
        "context",
        "theStringManager::GetFont(int) thiscall, ret 4.",
    ),
    Pin(
        "get_evict_font", 0x4A8850,
        "6A02E8C9FFFFFFC3",
        "context",
        "push 2; call GetFont; ret -- the font the Evict button uses.",
    ),
    Pin(
        "game_new", 0x4CE840,
        "558BEC568B750856E8F3B3000083C40485C0751A56E8160A010083C40485C0741056E8D9B3000083"
        "C40485C074E65E5DC3",
        "context",
        "operator new (cdecl): the allocator the constructor uses for each button (push 14h; call).",
    ),
    Pin(
        "set_speed", 0x468B80,
        "558BEC51568BF1578B7D083B7E200F84070100005381FFE7030000753533DB33FF391D303068000F"
        "8ECB0000000F1F008B0CBEE888D0FEFF84C074088B0CBEE86C010000473B3D303068007CE3E9A600"
        "0000E8490A03008BC8E852CC00008BD88B462085C07512F30F1005B4454F002B5E28F30F1145FCEB"
        "3B660F6EC08BC30F5BC0C1E81F660F6ECF0F5BC9F30F5EC8660F6EC3F30FE6C0F30F114DFCF20F58"
        "04C5C0454F00660F5AC0F30F59C1F30F2CC02BD833FF393D303068007E3766908B0CBEE8F8CFFEFF"
        "84C074208B0CBEE8AC00000084C07514F30F1045FC518B0CBEF30F11042453E864000000473B3D30"
        "3068007CCB8B5D088BCEE881FEFFFF89462CE8990903008BC8E8A2CB00008946288B4620895E2089"
        "46245B5F5E8BE55DC20400",
        "context",
        "Whole CGameTime::SetSpeed(int) thiscall, ret 4 on GameTime (0x683038): returns at once when unchanged, 999 pauses the registered timers, any other value rescales them and stores the speed at +20h (the old one at +24h).",
    ),
    Pin(
        "space_toggle", 0x49EAC8,
        "8B47148B80185B02003DE70300007C360519FCFFFFB90A000000568BF00F44F1B93830680050E88D"
        "A0FCFF8B4714B9C0FB650089B0185B0200E86A48FBFF5E32C05F5DC2040068E7030000B938306800"
        "E863A0FCFF8B47145F8180185B0200E703000032C05DC20400",
        "context",
        "The Space key's pause toggle: field [state+25B18h] >= 999 -> SetSpeed(field - 999) and field = that (10 if 0); else SetSpeed(999) and field += 999. GameTime is 0x683038. Resume also clears a key-state object, which the module does not need.",
    ),
    Pin(
        "increment_age", 0x4C4080,
        "558BEC8B450801015DC20400CCCCCCCC",
        "context",
        "CVillagerBio::IncrementAge(int): push ebp; mov ebp,esp; mov eax,[ebp+8]; add [ecx],eax; ret 4. Adding is all it does (followed by the 4 bytes of padding that make the run unique).",
    ),
    Pin(
        "timeflow_head", 0x4C4C30,
        "558BEC83EC145356578BF9897DF4E8DD49FDFF8BD88DB7F4870300B80C78FCFF895DFC2BC78945F0"
        "B81E0000008945F8",
        "context",
        "AllVillagersTimeflowUpkeep(bool) prologue: edi = this (the villager manager), the loop runs 30 villagers; esi = villager + 1BB84h.",
    ),
    Pin(
        "timeflow_eligible", 0x4C4CD4,
        "803E000F84C8010000807E04000F85BE0100008BBE74AFFEFF85FF0F84B001000083BE7CAFFEFF00"
        "0F8EA3010000",
        "context",
        "Loop body: [esi] active, [esi+4] left home, health [esi-15084h] > 0 (villager + 6B00h), then the catch-up calculation.",
    ),
    Pin(
        "timeflow_caps", 0x4C4D47,
        "807D0800754C8B45F08B8B185B020003C683F90574228B55F48B84106437020083F90A740583F914"
        "74073D18790000EB153DF85C0000EB0E8B4DF481BC086437020038950000760AC78670AFFEFF1879"
        "000081BB185B0200E70300007C0AC78670AFFEFF00000000",
        "context",
        "Catch-up cap by the speed field [state+25B18h]: fast (5) 9538h, normal (10) and any other 7918h, slow (20) 5CF8h; paused (>= 999) -> 0.",
    ),
    Pin(
        "timeflow_ticks", 0x4C4DAF,
        "8BCBE87A0AFBFF8B9ED0AEFEFF8BBE70AFFEFF898674AFFEFFE85348FDFF8BC8B889888888F7E78D"
        "BED0AEFEFFC1EA058BC233D2F7B1185B02008BCF508945EC",
        "context",
        "ticks = (accumulator * 88888889h >> 37) / [state+25B18h]; edi = &age (esi-15130h = villager + 6A54h); push eax; [ebp-14h] = eax (the NATIVE ticks); the next instruction is the call to IncrementAge the module retargets.",
    ),
    Pin(
        "timeflow_remainder", 0x4C4E73,
        "E8A847FDFF8B80185B02000FAF45EC8BD0C1E2042BD08B8670AFFEFF8BC8C1E2022BCA3BD01BC023"
        "C1898670AFFEFF8B45F8",
        "context",
        "After the age is added: the accumulator remainder is computed from the NATIVE ticks [ebp-14h], so extra ticks given to IncrementAge never touch the accumulator.",
    ),
    Pin(
        "timeflow_tail", 0x4C4EA5,
        "81C60CCC010083E8018945F80F85A9FDFFFF5F5E5B8BE55DC20400",
        "context",
        "Loop end: esi += 1CC0Ch (the villager stride), 30 villagers, ret 4.",
    ),
    Pin(
        "timeflow_caller", 0x4A7CF0,
        "56578BF9B9906F70006A00E830CF0100B9906F7000E806C701008B35E02F6800B9906F7000E876EB"
        "01003BC6",
        "context",
        "The caller of AllVillagersTimeflowUpkeep: mov ecx,0x706F90 (the villager manager); push 0; call.",
    ),
    Pin(
        "game_state_get", 0x499620,
        "558BEC6AFF68022C4F0064A1000000005051A100C6590033C5508D45F464A300000000A1885A6800"
        "85C0753D68FC610200E8EA51030083C4048945F0C745FC0000000085C0741B8BC8E842FDFFFFA388"
        "5A68008B4DF464890D00000000598BE55DC333C0A3885A68008B4DF464890D00000000598BE55DC3",
        "context",
        "theGameState::Get(): [0x685A88] is the singleton pointer (created on first use).",
    ),
    Pin(
        "game_state_load_head", 0x499DC0,
        "558BECB8AC5B0200E823500300A100C6590033C58945FC53568B75088BD985F60F85A1000000",
        "context",
        "theGameState::Load(int slot) entry: thiscall, ret 4 (slot 0 reads the header only).",
    ),
    Pin(
        "game_state_save_head", 0x49AA00,
        "558BEC837D0800568BF175208BD68D86205B0200F7DA6A001BD2689000000023D052E8D9B5FDFF5E"
        "5DC20400",
        "context",
        "theGameState::Save(int slot) entry: thiscall, slot 0 writes the header only, ret 4.",
    ),
    Pin(
        "game_state_load_speed", 0x499E87,
        "8D8D54A4FDFFE80EF4FFFF5668185B02008D8554A4FDFF8BCB50E80ABAFDFF84C00F84ED0400008B"
        "CB8D8554A4FDFFF7D968185B0200508D43081BC923C851E8B568030083C40C8D83FC630100B93830"
        "680050E841EBFCFF84C0",
        "context",
        "theGameState::Load(slot != 0): reads 25B18h bytes, copies them over this+8 (so the speed field +25B18h is the saved one) and calls CGameTime::LoadState (0x468A20) on +163FCh.",
    ),
    Pin(
        "game_state_save_time", 0x49AAA3,
        "8D86FC630100B93830680050E80CE0FCFF",
        "context",
        "theGameState::Save(slot != 0): CGameTime::SaveState (0x468AC0) into +163FCh.",
    ),
    Pin(
        "game_state_save_blob", 0x49AB2B,
        "FF75088D4608C786D85A0200E903000068185B0200508BCEE8B8B4FDFF5E5DC20400",
        "context",
        "theGameState::Save(slot != 0) end: writes 25B18h bytes from this+8, which include the speed field, then ret 4.",
    ),
    Pin(
        "calc_price_head", 0x48ACB0,
        "558BEC538B5D0856578BF1B9C052680053E82A0DFEFF83BED400000003",
        "context",
        "CScrollingStoreScene::CalcPrice(int item, bool *) head: ebx = the item; mov ecx, the inventory manager (0x6852C0); push ebx; call CInventoryManager::GetPrice (0x46B9F0, thiscall, the caller does not clean: ret 4). The store's every price starts here, so the Time Warp button asks the same function about the same item.",
    ),
    Pin(
        "purchase_spend", 0x48C0A4,
        "6A00518BCEE802ECFFFF8BF88BCFF7D96A0051660F6EC1B98C6568000F5BC0F30F110424E813C50200",
        "context",
        "HandlePurchaseItem: price = CalcPrice(item, 0); then push 0 (bool), push (float)-price, mov ecx, the CMoney static (0x68658C), call the money wrapper (0x4B85E0). This is how a store purchase pays; the Time Warp button pays the same way.",
    ),
    Pin(
        "money_spend_wrapper", 0x4B85E0,
        "FF742408F30F1044240851F30F110424E8BB92FCFFE8A6E7FFFFC20800",
        "context",
        "The money wrapper: pushes the bool and the float again and calls CMoney::Adjust (0x4818B0) with the same this, then the money goals check (0x4B6DA0); ret 8 (thiscall: float amount, bool).",
    ),
    Pin(
        "money_adjust_head", 0x4818B0,
        "558BECF30F1045080F5AC0568BF1F20F5806F20F1106",
        "context",
        "CMoney::Adjust(float amount, bool) head: the float argument is widened and added to the double at [this] (the balance) and stored back.",
    ),
    Pin(
        "store_time_warp_case", 0x48C79D,
        "8BB7185B0200B98C656800E8D355FFFFF20F10058C6568008D8619FCFFFFF20F5805F87F4F0081FEE70300008BCF0F4EC669C0B4F1FFFFF20F1145E850E8918DFEFF",
        "context",
        "HandleUpgrade's case for item 112h, the store's Time Warp: interest is paid on CMoney (0x68658C), the balance is read as a double from the same address, and the start time moves back 3,660 x the speed value (imul -0E4Ch).",
    ),
    Pin(
        "do_modal_head", 0x4737C0,
        "558BEC538A5D0C568BF1578B7D086A01897E08885E0CE855B6000084DB750D56E8EB0C00008BC8E8F4100000",
        "context",
        "ldwDialog::DoModal(scene, flag) head: the dialog is made active (SetActive(1)), and only when the flag is 0 "
        "ldwEventManager::Get() and SetModal(dialog) make it modal.",
    ),
    Pin(
        "event_manager_get", 0x4744D0,
        "558BEC6AFF68FF1C4F0064A1000000005051A100C6590033C5508D45F464A300000000A1745A680085C0753A6A04E83DA3050083C4"
        "048945F0C745FC0000000085C0741B8BC8E8F5FEFFFFA3745A68008B4DF464890D00000000598BE55DC333C0A3745A68008B4DF464"
        "890D00000000598BE55DC3CCCCCCCCCCCCCCCCCCCCCC558BEC83EC088D45F850E82C4A06008D45F850E8CF52060083C4088B401C8B"
        "E55DC3",
        "context",
        "Whole ldwEventManager::Get(): [0x685A74] is the singleton pointer (created on first use); then the small "
        "clock function after it, which makes the run unique.",
    ),
    Pin(
        "event_manager_set_modal", 0x4748E0,
        "558BEC8B018B0085C074188B4D0866903908740B8B400C85C075F55DC20400C64008015DC20400",
        "context",
        "Whole ldwEventManager::SetModal(handler): walks [[this]] (the first node) by +0Ch (next) to the node whose "
        "+0 is the handler and sets its byte +8 (modal) to 1; ret 4.",
    ),
    Pin(
        "event_manager_subscribe", 0x474920,
        "558BEC538B5D08568B318BCE578B7D0C5753E8490000006A10E8029F050083C40489450C85C074198B168A4D1089780489185F884808"
        "89500C89065E5B5DC20C00",
        "context",
        "ldwEventManager::Subscribe(handler, flags, modal): any node of the handler is removed, then a 10h-byte node "
        "{handler +0, flags +4, modal +8, next +0Ch = the old first} becomes the first.",
    ),
    Pin(
        "main_scene_ctor", 0x49BEA7,
        "8BF9897DE0E8EF2BFEFFC747082C055000C7470C04534F00C70734055000C7470860055000C7470C68055000",
        "context",
        "theMainScene's constructor stores its vtable (0x500534) into the scene.",
    ),
    Pin(
        "tip_check", 0x4A3024,
        "6846080000B9B0407000E84D940000C7434400000000B9B0407000E8DC8E000084C07540536A00B9B0407000E84B94000083F8FF75"
        "3780BBE4000000007542B9B0407000E8938F000083F8FF7433FFB3E00000008BCBE8F1BBFDFFC683E400000001EB1D",
        "context",
        "A tip is shown only when none is up: mov ecx, the CTutorialTip static (0x7040B0); call its showing getter; "
        "test al, al; jne; then the same static shows one.",
    ),
    Pin(
        "tip_show_head", 0x4ABDAD,
        "80BE10070000008B5D088DBBBCF7FFFF741783C8FF8B4DF464890D00000000595F5E5B8BE55DC20800C6861007000001",
        "context",
        "CTutorialTip's show: refused while +710h is set; else +710h = 1 before the tip's dialog.",
    ),
    Pin(
        "tip_do_modal", 0x4ABE99,
        "6A01FF750C8D8D40FFFFFF895DFCE81479FCFF",
        "context",
        "The tip's dialog: DoModal(scene, 1), the one DoModal call with the flag 1 (the game runs behind it).",
    ),
    Pin(
        "tip_showing_get", 0x4ABF20,
        "8A8110070000C3",
        "context",
        "CTutorialTip's showing getter: mov al, [ecx+710h]; ret.",
    ),
]

# --------------------------------------------------------------------------
# Variant-dependent addresses. The DLL does not know any of these numbers: it
# finds each pinned run in the live executable (the pins above are searched
# with their relocated fields and call/jump displacements wildcarded), and
# derives every address below from where its evidence landed (the start of a
# pin, an absolute field or a call target inside one). The values here are the
# core variant's link-time VAs, used only to build and prove that derivation.
# Every other number in this module (struct offsets, ids, speeds, margins) is
# the same in every variant and is compiled into the DLL.
# --------------------------------------------------------------------------
ADDRESS_CONSTANTS = (
    "OPTIONS_CTOR_LAST_CALL", "CONTROL_SET_CHECKED", "OPTIONS_HANDLE_MESSAGE", "OPTIONS_SLOT_HANDLE_MESSAGE",
    "OPTIONS_TEXT_COLOUR", "GET_EVICT_FONT", "GAME_NEW", "GRAPHICS_GET", "GRAPHICS_GET_IMAGE_GRID",
    "BUTTON_CTOR", "BUTTON_SET_TEXT", "SCENE_ADD_CONTROL", "GAME_TIME", "SET_SPEED",
    "GAME_STATE_INSTANCE_PTR", "VILLAGER_MANAGER", "INCREMENT_AGE", "TIMEFLOW_INCREMENT_AGE_CALL",
    "GAME_STATE_SLOT_LOAD", "GAME_STATE_SLOT_SAVE", "GAME_STATE_LOAD", "GAME_STATE_SAVE",
    "INVENTORY_MANAGER", "GET_PRICE", "MONEY", "MONEY_SPEND", "CALC_PRICE",
    "OPTIONS_DRAW", "OPTIONS_SLOT_DRAW", "OPTIONS_MOUSE", "OPTIONS_SLOT_MOUSE",
    "EVENT_MANAGER_PTR", "MAIN_SCENE_VTABLE", "TUTORIAL_TIP",
)


# Addresses only the tests need (the emulator harness starts game code at these and replaces the
# clock readers); derived exactly like ADDRESS_CONSTANTS but never given to the DLL.
TIMEFLOW = 0x4C4C30                   # CVillagerManager::AllVillagersTimeflowUpkeep(bool)
SPACE_TOGGLE = 0x49EAC8               # the Space key's pause toggle, entered with edi = the scene
CTOR_TAIL = 0x4A61F9                  # theOptionsDialog constructor, from AddControl(last check box)
STATE_NOW = 0x475830                  # theGameState's clock reader (called by SetSpeed and the upkeep)
GAME_TIME_SECONDS = 0x468B00          # CGameTime::Seconds()
TEST_ADDRESS_CONSTANTS = ("TIMEFLOW", "SPACE_TOGGLE", "CTOR_TAIL", "STATE_NOW", "GAME_TIME_SECONDS")

# The two `call rel32` sites the DLL re-points (written), and the function each one calls today.
CALL_SITES = {
    "OPTIONS_CTOR_LAST_CALL": "CONTROL_SET_CHECKED",
    "TIMEFLOW_INCREMENT_AGE_CALL": "INCREMENT_AGE",
}

# The five vtable slots the DLL replaces (written), and the function each one points to today.
# A slot is found as the one pointer to that function in the executable's data.
SLOTS = {
    "OPTIONS_SLOT_HANDLE_MESSAGE": "OPTIONS_HANDLE_MESSAGE",
    "OPTIONS_SLOT_DRAW": "OPTIONS_DRAW",
    "OPTIONS_SLOT_MOUSE": "OPTIONS_MOUSE",
    "GAME_STATE_SLOT_LOAD": "GAME_STATE_LOAD",
    "GAME_STATE_SLOT_SAVE": "GAME_STATE_SAVE",
}
# Save follows Load in theGameState's vtable.
SLOT_ADJACENT = ("GAME_STATE_SLOT_LOAD", "GAME_STATE_SLOT_SAVE")

# Core-variant addresses used only to prove RTTI chains; never emitted to the DLL.
CORE_ONLY_CONSTANTS = ("IMAGE_BASE", "OPTIONS_DIALOG_VTABLE", "GAME_STATE_VTABLE",
                       *TEST_ADDRESS_CONSTANTS, "TEST_ADDRESS_CONSTANTS",
                       "MONEY_ADJUST", "ITEM_INFO_TABLE", "STORE_TIME_WARP_PRICE",
                       "HANDLE_UPGRADE_INDEX", "HANDLE_UPGRADE_TABLE", "FIRST_UPGRADE_ITEM", "TIME_WARP_CASE",
                       "DO_MODAL", "EVENT_MANAGER_GET", "EVENT_MANAGER_SET_MODAL", "TUTORIAL_TIP_SHOWING_GET",
                       "CORE_MAKE_GAME_STATE_PATH")

# The Free and Guaranteed Cheats contract (every executable from the build after B205): a writable 1-byte
# section of this name, 0 as built, set to 1 by the patcher when the setting is ticked. The DLL finds it in
# the running executable's own section table; no section (every build up to B205), or any byte but 1, means
# the Time Warp is charged.
FREE_CHEATS_SECTION = ".vf2free"
