"""Add the Red Ball: sites in the B200 Virtual Families 2 executable (core variant).

Single source of truth for every place the companion DLL vf2ball_b200.dll touches or relies on. The DLL, the generator
(runtime/tools/gen_b200_ball_sites.py) and the tests refuse an executable that is not that build at these places.

The pins are the exact bytes of the core variant (no toggles) of the B200 link output built by
work/patch_mobile_furniture_pack.py. The addresses below were read from the core executable of the B211 release
("Virtual Families 2 - Modded B211.exe", sha256 1c99fb5f98b3f144...); the generator proves them again on any core
executable it is given (--b200) and on every other executable (--also), and the DLL looks for the bytes, not the
addresses.

The B200 image is relocated (DYNAMICBASE, .reloc) and each of the 32 matrix variants links to different addresses, so
the DLL holds no game address. It searches the live image for each pinned run (relocated fields and call/jmp
displacements are wildcards) and derives every address from where the runs were found.

What the game already has (Virtual Families 1 has the same; see docs/RED_BALL.md)
-------------------------------------------------------------------------------

The Ball is item 3 of the game's item table (itemInfo): one in stock (the count CInventoryManager::Reset copies into
the store's stock counts), never used up (uses -1, like the two gloves), $10, short text "Ball" (line 39Ah) and long
text line 39Bh, which is a placeholder: "Long Descrption" three times on three lines. Its picture is cell 4 of
InventoryItems.png (a red ball, the same picture as Virtual Families 1's) and its shadow is ball_shadow.png. Its code
is all there: CToolTray::HandleMouseUp drops it out of the tray (CBall::Drop: the ball flies off in the direction and
at the speed the mouse moved, bounces off walls and the ground, and is saved with the game), theMainScene draws and
moves it (CBall::Draw, CBall::Update), a click on it picks it up again (CBall::GetBallNearPoint, CBall::PickedUp,
CToolTray::PickupTool) and theGameState::Load puts it back (CBall::LoadState). Nothing in the family's behaviour reads
it. But no store page lists item 3, so the game never sells it. Virtual Families 1 is the same: its Flea Market's
first place starts as the Ball and the store's first opening overwrites it before anyone sees it.

What the DLL changes (two writes at install, each the 32-bit displacement of one call)
---------------------------------------------------------------------------------------

* CInventoryManager::GetCategoryItemCount(category) and GetCategoryItem(category, index) start, in every variant, with
  the patcher's head: a call of the executable's VF2GetExpandedFleaMarketCount(inventory, category) /
  VF2GetExpandedFleaMarketItem(inventory, category, index) (cdecl), whose answer is returned unless it is -1; on -1 the
  game's own body runs. The DLL points each of those two calls at a function of its own with the same arguments.
* For every page but the Flea Market (category 0Fh) the DLL's functions call the executable's function and return its
  answer unchanged.
* On the Flea Market the count is the page's own count plus one, and row 0 is the Ball; row n + 1 is the page's own
  row n. The page's own answers come from the game's whole function (GetCategoryItemCount / GetCategoryItem), called
  again with a flag set, so that the inner call goes straight to the executable's function: the 36 goods with "All
  36 Flea Market goods" on, the game's own 5 rotating goods with it off. Virtual Families 1 puts the Ball in the Flea
  Market's first place, so it is the first row here too.
* Everything else is the game's: the price ($10, the store's CalcPrice: the Prices slider and the price cheats
  apply), the stock (one; buying it sets the count to 0, so the row shows the store's owned checkmark and cannot be
  bought again until the count comes back, as Reset does for a new family), the tray (one use, never used up), the
  picture and every throw, bounce and pick-up.
* The long text: the first time the Flea Market asks for row 0, the DLL finds the game's own record of line 39Bh
  ({id, key, text, override}, the record whose key is "eString_BallLongDesc") and sets its override (the game's own
  localisation hook, which theStringManager::GetString returns when it is not 0) to the Ball's new text, translated
  by vf2tr_b200.dll when a translation has it. It checks again each time and sets it again only when another DLL
  changed it. Nothing else is written; no save, file or record of the game changes.

The DLL is started by vf2outfits_b200.dll (B200Outfits_Startup, which the executable's loader calls from theGame::Init
while the Fix Vanilla Game Bugs byte .vf2bugs is 1) when the patcher put it beside that DLL, so no executable byte is
added for it. It installs only while vf2ball.ini beside it says [Patches] RedBall=1.
"""
from __future__ import annotations

IMAGE_BASE = 0x400000
B200_EXE_NAME = "Virtual Families 2 - B200.exe"
CORE_SOURCE = "Virtual Families 2 - Modded B211.exe"      # where the addresses below were read
CORE_SOURCE_SHA256 = "1c99fb5f98b3f1441ac998ace31f5ce61583e8d112879404efaa4ab33599102c"

PATCHER_FOLDER = "Virtual Families 2 Patcher Files"
DLL_NAME = "vf2ball_b200.dll"
INI_NAME = "vf2ball.ini"
INI_SECTION = "Patches"
INI_KEY = "RedBall"
LOG_NAME = "vf2ball.log"
STARTUP = "B200Ball_Startup"
SETTING = "red_ball"
STATUS_MAGIC = 0x4C423242          # 'B2BL' little-endian: B, 2, B, L
HOST_DLL = "vf2outfits_b200.dll"   # starts this DLL (StartFixCompanion)


class Pin:
    """One exact run of the executable (whole instructions of the core variant, or a data run).

    dll: True = searched for by the DLL (emitted to the header); False = proved here and used by the tests only.
    A relocated 32-bit field and the 32-bit displacement of every call / jmp / jcc rel32 are wildcards when the run
    is looked for in another variant.
    """

    def __init__(self, name, va, hexbytes, note, dll=True, data=False):
        self.name = name
        self.va = va
        self.bytes = bytes.fromhex(hexbytes)
        self.note = note
        self.dll = dll
        self.data = data


# ---- layout (the same in every variant; compiled into the DLL)
FLEA_MARKET_CATEGORY = 0x0F        # EInventoryCategory of the Flea Market page
BALL_ITEM = 0x03                   # EInventoryItem of the Ball
BALL_SHORT_DESC_ID = 0x39A         # "Ball"
BALL_LONG_DESC_ID = 0x39B          # "Long Descrption" x 3: the placeholder the DLL's text replaces
BALL_LONG_DESC_KEY = "eString_BallLongDesc"
BALL_PLACEHOLDER = "Long Descrption\nLong Descrption\nLong Descrption"
RECORD_SIZE = 0x10                 # theStringManager's records: {id, key*, text*, override*}
RECORD_KEY = 0x04
RECORD_TEXT = 0x08
RECORD_OVERRIDE = 0x0C
COUNT_CALL_OFFSET = 0x08           # GetCategoryItemCount: the head's call of VF2GetExpandedFleaMarketCount
ITEM_CALL_OFFSET = 0x0B            # GetCategoryItem: the head's call of VF2GetExpandedFleaMarketItem
FLEA_ROWS_FIELD = 0x488            # CInventoryManager: the 5 listed Flea Market goods (the stock page)
FLEA_COUNT_FIELD = 0x49C           # how many are listed
ITEM_INFO_ROW = 0x24               # itemInfo: 9 dwords a row {item, stock, uses, price, ?, short, long, ?, ?}

# The Ball's store text (the long text line 39Bh shows on its Flea Market row and in the buy box). The DLL marks
# the same words TRA(..., BALL_TEXT_ROOM) so that a translation can give its own (src/vf2_patch_strings.json).
BALL_TEXT = ("A bouncy red ball. Drag it out of the tray and let go to throw it; click it to pick it up again. "
             "It never wears out.")
BALL_TEXT_ROOM = 160

# ---- core-variant addresses (the DLL derives these in every variant)
GET_CATEGORY_ITEM_COUNT = 0x46B720  # CInventoryManager::GetCategoryItemCount(category) thiscall, ret 4
GET_CATEGORY_ITEM = 0x46B260        # CInventoryManager::GetCategoryItem(category, index) thiscall, ret 8
COUNT_CALL = GET_CATEGORY_ITEM_COUNT + COUNT_CALL_OFFSET
ITEM_CALL = GET_CATEGORY_ITEM + ITEM_CALL_OFFSET

# ---- test-only (derived like the others, never given to the DLL)
EXPANDED_COUNT = 0x4BC490           # VF2GetExpandedFleaMarketCount(inventory, category) cdecl (generated)
EXPANDED_ITEM = 0x4BC510            # VF2GetExpandedFleaMarketItem(inventory, category, index) cdecl (generated)
FLEA_COUNT_CASE = 0x46B7F3          # GetCategoryItemCount, jump-table entry 0Fh: MaybeUpdateRotatingItems; the count
FLEA_ITEM_CASE = 0x46B5BC           # GetCategoryItem, jump-table entry 0Fh: index in 0..count-1 -> the listed good
BALL_ITEM_INFO = 0x574EA4           # itemInfo rows 1..3: the Praising Glove, the Scolding Glove and the Ball
BALL_LONG_DESC_RECORD = 0x594BD8    # the string record of line 39Bh

CORE_ONLY_CONSTANTS = ("GET_CATEGORY_ITEM_COUNT", "GET_CATEGORY_ITEM", "COUNT_CALL", "ITEM_CALL", "EXPANDED_COUNT",
                       "EXPANDED_ITEM", "FLEA_COUNT_CASE", "FLEA_ITEM_CASE", "BALL_ITEM_INFO",
                       "BALL_LONG_DESC_RECORD")

PINS = [
    Pin(
        "category_count_head", GET_CATEGORY_ITEM_COUNT,
        "558BEC51FF750851E8630D050083C4085983F8FF74045DC204008B4508568BF183F8150F87D8000000FF24852BB84600",
        "CInventoryManager::GetCategoryItemCount(category) thiscall, ret 4: the patcher's head (push ecx; "
        "VF2GetExpandedFleaMarketCount(this, category); pop ecx; return it unless -1), then the game's own body: "
        "a category above 15h returns 0, else its jump table. The DLL replaces the head call's displacement (+9).",
    ),
    Pin(
        "category_item_head", GET_CATEGORY_ITEM,
        "558BEC51FF750CFF750851E8A012050083C40C5983F8FF74045DC208008B4508568B750C578BF983F8150F8729040000FF2485C1B64600",
        "CInventoryManager::GetCategoryItem(category, index) thiscall, ret 8: the patcher's head "
        "(VF2GetExpandedFleaMarketItem(this, category, index); return it unless -1), then the game's own body and "
        "its jump table. The DLL replaces the head call's displacement (+0Ch).",
    ),
    Pin(
        "flea_count_case", FLEA_COUNT_CASE,
        "E8080700008B869C0400005E5DC20400",
        "GetCategoryItemCount's jump-table entry 0Fh (the Flea Market): MaybeUpdateRotatingItems(), then the count of "
        "listed goods [this+49Ch]. Proves that category 0Fh is the Flea Market page.",
        dll=False,
    ),
    Pin(
        "flea_item_case", FLEA_ITEM_CASE,
        "85F60F88F50000003BB79C0400000F8DE90000008B84B7880400005F5E5DC20800",
        "GetCategoryItem's jump-table entry 0Fh: an index from 0 to [this+49Ch] - 1 gives the listed good "
        "[this+488h+index*4], any other 0.",
        dll=False,
    ),
    Pin(
        "ball_item_info", BALL_ITEM_INFO,
        "0100000010270000FFFFFFFF0000000000000000980300000000000000000000000000000200000010270000FFFFFFFF"
        "0000000000000000990300000000000000000000000000000300000001000000FFFFFFFF0A000000000000009A030000"
        "9B0300000000000000000000",
        "itemInfo rows 1..3 {item, stock, uses, price, 0, short text, long text, 0, 0}: the Praising Glove and the "
        "Scolding Glove (10,000 in stock, never used up, free, lines 398h / 399h) and the Ball (1 in stock, never "
        "used up, $10, lines 39Ah / 39Bh).",
        dll=False, data=True,
    ),
]
