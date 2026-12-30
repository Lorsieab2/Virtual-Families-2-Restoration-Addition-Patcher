"""Details Screen Upgrades: every site in the B200 Virtual Families 2 executable that vf2upgrades_b200.dll uses.

The owner (2026-12-07): "put the upgrades button that vv has in its details screen (vf2 should use its Upgrade Me!
button) to implement the following: change appearance / set age to 18 / the upgrade that makes people up to 35
years younger / grant running", and "implement change appearance that vv does in vf 1 and 2". The Virtual Villagers
patcher's Villager Details "Upgrades" window (native/vv2_origins_icons: dialog 212, ConfirmVV2Upgrade,
ShowVV2UpgradeResult, ShowVV2AppearanceChooser) is the model; docs/DETAILS_UPGRADES.md has every decision.

What the game does today (theVillagerScene.obj, the B200 desktop object file, which keeps its symbols):
theVillagerScene::HandleMouse(int kind, ldwPoint) -- for kind 3 (the button let go), a point inside the 90 x 90
square at the screen's top left ([this+90h] .. +5Ah wide, y up to 5Ah: upgradeMeButton.png, drawn there by
DrawScene) -- plays sound 5Bh (CSound::Play, +5Eh), fetches the member shown (ebx, from theGameState+25CC4h), sets
the store's page to 12h (a member with a career) or 13h (without: CVillagerSkills::CareerType) and switches the game
to scene 0Fh (the store). That is the Upgrade Me! button: it opens the store's own page of upgrades for that member.

The DLL retargets that one CSound::Play call (+5Eh) to its own stub. The stub plays the sound exactly as before, then
opens the Upgrades window for the member shown (ebx). When the player picks the row "Upgrade Me! (the store)" the stub
returns to +63h and the game opens its store page exactly as before; anything else (a row bought, Cancel, Esc) returns
through the function's own tail (+160h: pop edi, pop esi, xor al, al, pop ebx, pop ebp, ret 0Ch), the path every other
click that is not a button takes, so the Details screen stays open.

Money: the store's own purchase (CScrollingStoreScene::HandlePurchaseItem) pays with the money wrapper (thiscall on the
CMoney static: float amount, bool; CMoney::Adjust, then the money goals check). The DLL pays the same way: the same
two runs Time Controls proves (runtime/b200_time_sites.py: purchase_spend, money_spend_wrapper), found here by the
same bytes and masks.

The family: runtime/b200_looks_sites.py (the header the Change Sex and Original Looks DLLs share): the villager
manager, the Family Tree and theGameState, and the layout of a villager and a Family Tree entry.

Like every B200 companion the DLL holds NO game address: each pin is the exact bytes of the stock code with wildcards
where a relocated field or a call displacement sits (from the object file's own relocations); the DLL finds every pin
in the live image exactly once and derives each address from where it was found, all or nothing.
runtime/tools/gen_b200_upgrades_sites.py renders the C header and, given an executable, proves every pin is found
exactly once and every derivation.
"""
from __future__ import annotations

IMAGE_BASE = 0x400000
PATCHER_FOLDER = "Virtual Families 2 Patcher Files"
DLL_NAME = "vf2upgrades_b200.dll"
INI_NAME = "vf2upgrades.ini"
INI_SECTION = "Patches"
INI_KEY = "DetailsUpgrades"
STARTUP = "B200Upgrades_Startup"
STATUS_EXPORT = "B200Upgrades_Status"
STATUS_MAGIC = 0x50553242               # 'B2UP'
SETTING = "details_upgrades"
HOST_DLL = "vf2outfits_b200.dll"        # starts this DLL (StartFixCompanion)


class Pin:
    """One exact run of the executable. `wild` lists the offsets of the 4-byte fields that are wildcards (a relocated
    address or a call's displacement)."""

    def __init__(self, name: str, hexbytes: str, wild: tuple[int, ...], note: str):
        self.name = name
        self.bytes = bytes.fromhex(hexbytes)
        self.wild = wild
        self.note = note

    def mask(self) -> bytes:
        m = bytearray(len(self.bytes))
        for off in self.wild:
            for k in range(4):
                m[off + k] = 1
        return bytes(m)


# theVillagerScene::HandleMouse(int, ldwPoint) thiscall, ret 0Ch: the whole stock function (361 bytes), from
# theVillagerScene.obj; the wildcards are the object file's own DIR32 and REL32 relocations.
HANDLE_MOUSE = Pin(
    "vs_handle_mouse",
    "558BEC5356578BF1E800000000B9000000008B80C45C020050E8000000008B96900000008BD88B4D088D7A5A83E902747583E9010F8526"
    "0100008B450C3BC20F8C1B0100003BC70F8F13010000837D105A0F87090100006A5BB900000000E8000000008D8B8C6B0000E8000000"
    "00F7D81BC083C01350E8000000008BC8E800000000E8000000005F5E5B8B88B85C02008988BC5C0200C780B85C02000F00000032C05D"
    "C20C008B4D0C8B45103B8E940000007C373B8E9C0000007F2F3B86980000007C273B86A00000007F1F6A5BB900000000E80000000"
    "05FC786840000000000000032C05E5B5DC20C003B8EA40000007C373B8EAC0000007F2F3B86A80000007C273B86B00000007F1F6A5BB"
    "900000000E8000000005FC786840000000200000032C05E5B5DC20C003B8EB40000007C2E3B8EBC0000007F263B86B80000007C1E3B"
    "86C00000007F166A5BB900000000E800000000C78684000000010000005F5E32C05B5DC20C00",
    (9, 14, 26, 90, 95, 106, 119, 126, 131, 207, 212, 270, 275, 333, 338),
    "Whole theVillagerScene::HandleMouse(int kind, ldwPoint) thiscall, ret 0Ch. Kind 3 inside the Upgrade Me! "
    "square: push 5Bh; mov ecx, the CSound static; call CSound::Play (+5Eh); the member shown is ebx; the store page "
    "12h / 13h; the game's scene 0Fh. +160h is the tail every other click takes (pop edi, pop esi, xor al, al, "
    "pop ebx, pop ebp, ret 0Ch).",
)

# The same two runs runtime/b200_time_sites.py proves for Time Controls (its header's purchase_spend and
# money_spend_wrapper, the same bytes and masks).
PURCHASE_SPEND = Pin(
    "purchase_spend",
    "6A00518BCEE802ECFFFF8BF88BCFF7D96A0051660F6EC1B98C6568000F5BC0F30F110424E813C50200",
    (6, 24, 37),
    "CScrollingStoreScene::HandlePurchaseItem: price = CalcPrice(item, 0); push 0 (bool), push (float)-price, mov "
    "ecx, the CMoney static (+18h), call the money wrapper (+24h). This is how a store purchase pays.",
)
MONEY_SPEND_WRAPPER = Pin(
    "money_spend_wrapper",
    "FF742408F30F1044240851F30F110424E8BB92FCFFE8A6E7FFFFC20800",
    (17, 22),
    "The money wrapper: pushes the bool and the float again and calls CMoney::Adjust with the same this, then the "
    "money goals check; ret 8 (thiscall: float amount, bool).",
)

# The store's price function, whole: CScrollingStoreScene::CalcPrice(int item, bool *) as every patched executable has
# it (work/patch_mobile_furniture_pack.py): GetPrice, the sale half, then both returns (the career's at +79h, the
# ordinary one at +83h) jump to the stub at +8Ch, `push eax; call VF2ApplyPriceMultiplier; add esp, 4` and the
# epilogue. VF2ApplyPriceMultiplier (cdecl, int -> int) applies the price cheats and the Difficulty Sliders' 0.1-10x
# Prices (the owner, 2026-11-29: the sliders stack with the cheats). The Upgrades window's four prices go through it,
# as the Virtual Families 1 patcher's do (vf1fun DuPrice) and Time Controls' Time Warp does.
CALC_PRICE = Pin(
    "calc_price",
    "558BEC538B5D0856578BF1B930BC690053E81A0CFEFF83BED40000000"
    "38BF8741A8D4BFC83F907770EB980016900E8ED9FFDFF84C0750432C9EB0B8BC7B101992BC28BF8D1FF8B450C85C0740288"
    "08E83CE9000081FB0F0100007527" "8B80C45C020083F8FF741C50B958567200E83E7E04008B80906B0000400FAFC7E90B0000"
    "0090908BC7E9020000009090" "50E87E3F030083C4045F5E5B5DC20800",
    (12, 18, 42, 47, 80, 105, 110, 125, 134, 142),
    "CScrollingStoreScene::CalcPrice(int item, bool *) whole; thiscall, ret 8. Both returns jump (+7Ch, +85h) to the "
    "multiplier stub at +8Ch: push eax; call VF2ApplyPriceMultiplier (+8Dh); add esp, 4.",
)

# The patcher's own store row Set Age to 18 (VF2SetSelectedVillagerAge(360), inside the purchase): the villager selected is
# manager + 30-place index * 1CC0Ch in eax, and only the age is written. The DLL replaces the write (+11h, 10 bytes) by a
# call to its own, which moves the age lived through and a pregnancy too. Not found once, it is left as it is and
# everything else still installs, so it is not one of PINS.
SET_AGE_18 = Pin(
    "set_age_18",
    "69C00CCC0100" "0500000000" "0F8400000000" "C780546A000068010000",
    (7, 13),
    "The patcher's Set Age to 18 row: imul eax, eax, 1CC0Ch; add eax, the villagers; je; mov dword [eax+6A54h], 168h.",
)
SET_AGE_WRITE = 0x11                    # set_age_18: C7 80 imm32 imm32, the 10 bytes replaced

# The Money Doubler and the Food Doubler (the owner, 2026-12-13): their owned bits are kept per save in a file beside
# it, as the Scrollable Item Slots and Furniture Layering files are: theGameState's Load and Save vtable slots are
# chained (another companion's handler there is chained to), and these three runs are runtime/b200_layers_sites.py's
# own (the same bytes and masks; the first 5 bytes of Load and Save are wildcards, Up to 28 Children's entry jmp).
GS_CTOR = Pin(
    "gs_ctor",
    "558BEC6AFF68C82B4F0064A100000000505156A100C6590033C5508D45F464A3000000008BF18975F08D4E08E8BFFEFFFF8BCEE808C1"
    "FDFFC70654C54F00B9E8C0B600C786D85C020000040000C786DC5C020000030000C686E05C020000C786C05C020000000000C786B85C"
    "020002000000C745FC00000000C705E8C0B600F4010000C705ECC0B600F4010000E87E4E0300B9E8C0B600E8F4500300C786C45C0200"
    "FFFFFFFFE8A5B1FDFF83C0788BCE8986E45C0200E8C50600006A008BCEE84C09000084C075078BCEE8D10500008BC68B4DF464890D00"
    "000000595E8BE55DC3",
    (6, 20, 45, 52, 58, 63, 123, 133, 142, 147, 152, 167, 183, 192, 203),
    "theGameState::theGameState(): stores the vtable (+3Ah) and loads the settings file directly, Load(0) (+0BFh).",
)
GS_LOAD = Pin(
    "gs_load",
    "558BECB8AC5B0200E823500300A100C6590033C58945FC53568B75088BD985F60F85A10000005668900000008D856CFFFFFF50E8B8BA"
    "FDFF84C00F849B050000578BFB8D83205B0200F7DF8DB56CFFFFFF68A8C54F001BFFB92400000023F86A00F3A568B0C54F00E8B3B8FD"
    "FF83C40C5F85C0741B5EC683295B020001B0015B8B4DFC33CDE8564D03008BE55DC2040068A8C54F006A0068C0C54F00E87FB8FDFF83"
    "C40C85C00F841B0500005EC683295B020000B0015B8B4DFC33CDE81F4D03008BE55DC204008D8D54A4FDFFE80EF4FFFF5668185B0200"
    "8D8554A4FDFF8BCB50E80ABAFDFF84C0",
    (0, 1, 9, 14, 34, 52, 60, 82, 100, 105, 134, 145, 152, 157, 168, 189, 206, 226),
    "theGameState::Load(int slot), head: 0 = the settings file, 1..5 a family; ret 4.",
)
GS_SAVE = Pin(
    "gs_save",
    "558BEC837D0800568BF175208BD68D86205B0200F7DA6A001BD2689000000023D052E8D9B5FDFF5E5DC204008D8668010000B9B8F459"
    "0050E8C373F6FF",
    (0, 1, 35, 51, 57),
    "theGameState::Save(int slot), head: 0 = the settings file, 1..5 a family; ret 4.",
)
GS_VTABLE_FIELD = 0x3A                  # gs_ctor: mov dword ptr [esi], imm32 (the vtable)
GS_CTOR_LOAD_CALL = 0xBF                # gs_ctor: E8 rel32 to theGameState::Load (the settings file)
GS_LOAD_VSLOT = 0x34                    # theGameState vtable slot 13
GS_SAVE_VSLOT = 0x38                    # theGameState vtable slot 14
LDW_PATH_VSLOT = 0x0C                   # theGameState vtable +0Ch: MakeGameStatePath(slot)
SAVE_BACKUP_OFFSET = 0x14               # ldwGameState::Save keeps the previous save at slot + 20
DOUBLERS_FOLDER = "Doublers"             # <save folder>\Virtual Families 2 Patcher Data\Doublers\<save file>.dat
DOUBLERS_MAGIC = b"VF2DBLRS"
DOUBLERS_FILE_VERSION = 1
DOUBLERS_FILE_SIZE = 48                 # the 36-byte header, the bits (4), the FNV-1a 64 checksum (8)
DOUBLERS_BITS_WORD = 2                  # the DLL's own four words: spare, spare, the bits, spare
DOUBLER_MONEY_BIT = 1
DOUBLER_FOOD_BIT = 2

# The Doublers' four payments and the new family's reset. Each is one call (or tail jump) the DLL retargets to its own
# handler, which doubles the amount and goes on to what the call called before (the patcher's Salary Payouts and Food
# Gained code in the published executables), so both sliders still work and stack.
#   pay_upkeep       AllVillagersRealtimePhysiologyAndProductivityUpkeep: a salary payment (salary x 6 / 24)
#   pay_career       CVillagerSkills::AdvanceCareer: the pay for a job done (salary x 0.06), a career event's too
#   food_grocery     the kitchen: a grocery bag put away (150, an organic one 250)
#   food_fundraiser  CEventTheSchoolFundraiser::ImpactGame: 100 food for $25, a tail jump
PAY_UPKEEP = Pin(
    "pay_upkeep",
    "8B83A40000006A0151B9000000008D044003C0660F6EC00F5BC0F30F5E0500000000F30F110424E800000000837B485A",
    (0x0A, 0x1E, 0x28),
    "The hourly salary: CMoney::Adjust(float, bool 1), the call at +27h; the CMoney static at +0Ah.",
)
PAY_CAREER = Pin(
    "pay_career",
    "F30F1045FC6A0151B900000000F30F110424E800000000807D1000",
    (0x09, 0x13),
    "AdvanceCareer's pay: CMoney::Adjust(float, bool 1), the call at +12h; the CMoney static at +9.",
)
FOOD_GROCERY = Pin(
    "food_grocery",
    "6A03B900000000E80000000056B900000000E800000000813D00000000E80300007C0E",
    (0x03, 0x08, 0x0E, 0x13, 0x19),
    "A grocery bag: CFoodStore::Adjust(esi), the call at +12h; the CFoodStore static at +3 and +0Eh.",
)
FOOD_FUNDRAISER = Pin(
    "food_fundraiser",
    "558BEC837D080075266A0151B900000000C704240000C8C1E800000000C7450864000000B9000000005DE9000000005DC20400",
    (0x0D, 0x19, 0x25, 0x2B),
    "The School Fund-raiser's 100 food: jmp CFoodStore::Adjust at +2Ah; the CFoodStore static at +25h.",
)
GS_NEW_FAMILY = Pin(
    "gs_new_family",
    "6A00B900000000C786B8E3000000000000E800000000B900000000E800000000B900000000E800000000B900000000E800000000"
    "B900000000E800000000B900000000E800000000B900000000E800000000B900000000E800000000",
    (0x03, 0x12, 0x17, 0x1C, 0x21, 0x26, 0x2B, 0x30, 0x35, 0x3A, 0x3F, 0x44, 0x49, 0x4E, 0x53, 0x58),
    "theGameState::Init(), its end (a new family, Start Over, and before a load): one Reset() after another. The call "
    "at +1Bh (no argument) is retargeted; the Scrollable Item Slots DLL takes the one at +57h.",
)
PAY_UPKEEP_MONEY, PAY_UPKEEP_CALL = 0x0A, 0x27
PAY_CAREER_MONEY, PAY_CAREER_CALL = 0x09, 0x12
FOOD_GROCERY_STORE, FOOD_GROCERY_CALL = 0x0E, 0x12
FOOD_FUND_STORE, FOOD_FUND_JUMP = 0x25, 0x2A
NEW_FAMILY_CALL = 0x1B
# All five or none: without them the window still opens, and the two Doubler rows refuse and say why.
DOUBLER_PINS = (PAY_UPKEEP.name, PAY_CAREER.name, FOOD_GROCERY.name, FOOD_FUNDRAISER.name, GS_NEW_FAMILY.name)

PINS = [HANDLE_MOUSE, PURCHASE_SPEND, MONEY_SPEND_WRAPPER, CALC_PRICE, GS_CTOR, GS_LOAD, GS_SAVE,
        PAY_UPKEEP, PAY_CAREER, FOOD_GROCERY, FOOD_FUNDRAISER, GS_NEW_FAMILY]
# calc_price is the patcher's own generated code, not stock: the stock B200 core has no multiplier stub. It must be
# found once in every patched (matrix) executable; where it is not found once, the DLL still installs and charges the
# base prices (Free and Guaranteed Cheats still makes them free). Every other pin is stock and required, but the
# Doublers' five (DOUBLER_PINS).
GENERATED_PINS = (CALC_PRICE.name,)
OPTIONAL_PINS = GENERATED_PINS + DOUBLER_PINS     # not found once: the DLL still installs, without what needs it
PRICE_STUB = 0x8C                       # calc_price: push eax; call rel32 (the multiplier); add esp, 4
PRICE_CALL = 0x8D                       # calc_price: E8 rel32 to VF2ApplyPriceMultiplier
PRICE_JUMPS = (0x7C, 0x85)              # calc_price: the two returns' jmp rel32 to the stub
FREE_SECTION = ".vf2free"               # Free and Guaranteed Cheats: the executable's 1-byte section holds 1

# Offsets in the pins (each checked by the generator against the bytes).
SOUND_CALL = 0x5E                       # HandleMouse: E8 rel32, CSound::Play(5Bh) -- retargeted to the stub
STORE_RESUME = 0x63                     # HandleMouse: where the stock code goes on after the sound (the store page)
CLICK_TAIL = 0x160                      # HandleMouse: pop edi; pop esi; xor al, al; pop ebx; pop ebp; ret 0Ch
SOUND_ID = 0x5B                         # push 5Bh before the call
MONEY_OPERAND = 0x18                    # purchase_spend: mov ecx, imm32 (the CMoney static)
MONEY_CALL = 0x24                       # purchase_spend: E8 rel32 to the money wrapper

# The member (CVillager, runtime/b200_looks_sites.py and docs/vf2-save-format.md).
VILLAGER_AGE = 0x6A54                   # age units, 20 a year (theVillagerScene shows age / 20)
VILLAGER_STATE = 0x6AF4                 # CVillagerState
STATE_LIVED = 0x08                      # the age unit lived through so far (the upkeep counts it up to the age)
STATE_HEALTH = 0x0C                     # 0: dead
STATE_PREGNANT = 0x24                   # the age at conception, 0 none
STATE_ENERGY = 0x34
STATE_HAPPINESS = 0x38
STATE_HUNGER = 0x40                     # Fed = 100 - hunger
VILLAGER_CAREER = 0x6B8C                # CVillagerSkills: the career, -1 none (CVillagerSkills::CareerType)
VILLAGER_LIKES = 0x1BC34                # CLikeList: int[3], -1 empty (CLikeList::Add: the first -1 place)
VILLAGER_DISLIKES = 0x1BC40             # CDislikeList: int[3]
LIKE_COUNT = 121                        # CLikeList::Add(void): rand(121)
RUNNING_LIKE = 0x1D                     # "running" in the Likes text (string 7AFh), the Add Running Like row's like
UNITS_PER_YEAR = 20
OLD_HEAD_AGE = 0x384                    # 900: from 45 years every draw takes the old head (bigheads10, heads10)

# The Virtual Villagers patcher's rows (native/vv2_origins_icons: vv2_detail_action_costs and the row texts), in
# dollars here: Virtual Families has no tech points (docs/DETAILS_UPGRADES.md, decisions).
COST_YOUTH = 50_000
COST_RUNNING = 40_000
COST_AGE_18 = 50_000
COST_APPEARANCE = 5_000
# The whole family's rows (the owner, 2026-12-13): VV2's Tech screen "Grant Running to All Villagers" and "All Villagers
# are Exactly 18", 1,000,000 tech points each (vv2_origins_icons.rc:79-97), in dollars.
COST_ALL = 1_000_000
# The Money Doubler and the Food Doubler (the owner, 2026-12-13): VV's Tech Point Doubler and Food Point Doubler,
# 500,000 tech points each (vv2_origins_icons.c VV2_DOUBLER_COST), in dollars.
COST_DOUBLER = 500_000
# VV2's Tech screen "Change Appearance for All" (the owner, 2026-12-13): 450,000 tech points, in dollars.
COST_APPEARANCE_ALL = 450_000
YOUTH_UNITS = 700                       # Grant Youth: 35 years younger ...
YOUTH_FLOOR_UNITS = 100                 # ... but never under 5 years
AGE_18_UNITS = 360
GROWN_UP_UNITS = 360                    # 18: the Story page's grown-up (b200story.cpp kGrownUpUnits)

# Change Appearance: the rows of the game's people sheets (src/vf2_people_pictures.py).
HEAD_COUNT = 50
BODY_COUNT = 50
HOLIDAY_BODIES = (50, 51, 52, 53)       # the patcher's Holiday outfits, when their pictures are in the game folder
