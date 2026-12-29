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

PINS = [HANDLE_MOUSE, PURCHASE_SPEND, MONEY_SPEND_WRAPPER, CALC_PRICE]
# calc_price is the patcher's own generated code, not stock: the stock B200 core has no multiplier stub. It must be
# found once in every patched (matrix) executable; where it is not found once, the DLL still installs and charges the
# base prices (Free and Guaranteed Cheats still makes them free). Every other pin is stock and required.
GENERATED_PINS = (CALC_PRICE.name,)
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
YOUTH_UNITS = 700                       # Grant Youth: 35 years younger ...
YOUTH_FLOOR_UNITS = 100                 # ... but never under 5 years
AGE_18_UNITS = 360
GROWN_UP_UNITS = 360                    # 18: the Story page's grown-up (b200story.cpp kGrownUpUnits)

# Change Appearance: the rows of the game's people sheets (src/vf2_people_pictures.py).
HEAD_COUNT = 50
BODY_COUNT = 50
HOLIDAY_BODIES = (50, 51, 52, 53)       # the patcher's Holiday outfits, when their pictures are in the game folder
