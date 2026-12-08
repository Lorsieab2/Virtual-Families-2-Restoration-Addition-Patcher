"""Free Placement: every site in the B200 Virtual Families 2 executable (core variant) that vf2freeplace_b200.dll uses.

The owner (2026-12-07): "and free placement of everything!!! (both these patches default on in owners defaults and
defaults)".

How the stock game decides where a piece of furniture may go (each step traced in the core executable;
tests/test_b200_free_placement.py runs the game's own code):
* a piece in the hand moves with the mouse by whole pixels (theMainScene::HandleMouseMove gives
  CFurnitureManager::MoveFurniture the mouse's movement; no grid). After each move, MoveFurniture asks IsLegalSpot
  for the piece's new place and keeps the answer in +9020h (the piece is drawn green or red). Turning a piece
  (HandleMouseDown, the rotate buttons +9050h / +9060h) asks the same for its new orientation;
* IsLegalSpot(x, y): no piece in the hand (+9010h = -1) or not a piece of furniture: no. The middle of the piece's
  picture (GetImageGrid of sFurnitureInfo +4, GetCellRect(0)) above y 7Eh: no. On the sell area: yes. A piece with no
  content blocks (sFurnitureInfo +58h = 0, or none for its orientation): yes. Otherwise
  CContentMapUtil::IsLegalUnderFMapBlock(the place snapped down to 8 pixels, block): for every non-zero cell of the
  piece's content block (sContentBlock: x and y offsets in pixels, width and height in 8-pixel cells, the cells), the
  map cell under it (CContentMap, 256 x 256 cells) must be on the map, not of material 5, must not hold a different
  object of its own (both non-zero), and must match the rule the block's cell names (its redirector: 1 the same
  blocking, 2 the same material, 3 the same object, 4 blocking and material);
* letting go (DropFurniture): a legal place is kept as it is, to the pixel (only a place found by its search for the
  nearest legal place is snapped to 8 pixels); the piece goes to the end of the list (RearrangeFurnitureList) and its
  block is written into the map (ApplyFmapContent: CContentMap::ApplyContentBlock at ((x - block x) / 8, (y - block
  y) / 8): each written cell keeps the old object, material and hotspot when the block's are 0, blocks when either
  does, and keeps the old redirector), the old cells kept to take it back (UndoFmapContent takes back the pieces
  after it, then it, then writes theirs again: overlapping blocks come and go cleanly). Picking a piece up takes its
  block back out of the map; CWorldPath::PathIsBlocked says a cell is blocked when it blocks or (for walking) is of
  material 5. The save keeps each piece's x, y and orientation; LoadState puts a piece in the world with y under 74h
  at y 74h and writes the blocks again in the list's order.

What the DLL does (started by vf2outfits_b200.dll, which the executable's loader starts while Fix Vanilla Game Bugs
is on; the patcher ships it only with the Free Placement setting on): the IsLegalSpot calls of MoveFurniture and of
the rotate buttons go to FreeLegal. The game's own IsLegalSpot answers first and a yes is kept as it is. A no is
looked at again with the rules that keep a piece where the game can still use it and where it reloads the same:
* the game's own limits stay: a piece in the hand that is furniture and not a pet, its middle above y 7Eh, and its y
  at least 74h (so the stock game loads it exactly where it was put);
* every non-zero cell of its block, at the cells ApplyContentBlock will write, is on the map and not on material 5;
* it may cover another piece of furniture's cells (the redirector rules and the object rule are lifted), but never
  an object of the house itself (an object no piece of furniture wrote there), never another thing's hotspot with a
  blocking cell, and never a cell whose hotspot would hide its own;
* the guard: the walkable cells (not blocking, not material 5) of every region of the house of at least 16 cells
  stay connected to each other with the piece written in (no door, hallway or room is closed off, nobody is shut
  in), and some walkable cell next to the piece belongs to a region of at least 256 cells (it can be reached).
The search for a legal place when a piece is let go on a place that is not, the snap of a place that search found,
and everything else are the game's own. A pet keeps the game's own rules.

Like every B200 companion it holds NO game address: each pin is the exact bytes of the B200 link output (core variant)
with wildcards where a relocated field or a call/jmp rel32 displacement sits; the DLL finds every pin in the live image
exactly once and derives each address from where it was found. runtime/tools/gen_b200_freeplace_sites.py proves every
pin and derivation with capstone + pefile and renders the C header the DLL is built from.
"""
from __future__ import annotations

import b200_history_sites as H
import b200_layers_sites as L

IMAGE_BASE = H.IMAGE_BASE
PATCHER_FOLDER = H.PATCHER_FOLDER
DLL_NAME = "vf2freeplace_b200.dll"
STARTUP_EXPORT = "B200FreePlace_Startup"
STATUS_EXPORT = "B200FreePlace_Status"
STATUS_MAGIC = 0x50463242               # 'B2FP'
SETTING = "free_placement"

# CFurnitureManager (the same layout Furniture Layering proves).
FM_COUNT = L.FM_COUNT
FM_RECORDS = L.FM_RECORDS
FM_RECORD_SIZE = L.FM_RECORD_SIZE
REC_ITEM = L.REC_ITEM
REC_FLAGS = L.REC_FLAGS
REC_ORIENTATION = L.REC_ORIENTATION
REC_X = L.REC_X
REC_Y = L.REC_Y
FM_HELD = L.FM_HELD
FM_ON_SELL_AREA = 0x9021                # a byte IsLegalSpot sets: the piece is over the sell area
INFO_IMAGE = L.INFO_IMAGE
INFO_FMAP_COUNT = L.INFO_FMAP_COUNT
INFO_BLOCKS = L.INFO_BLOCKS
ORIENTATIONS = L.ORIENTATIONS
FIRST_FURNITURE = 0x1AD                 # IsLegalSpot: item - 1ADh must be at most the build's furniture span
ITEM_SPAN_AT = 0x32                     # fm_is_legal: the span's 32-bit field (a wildcard of the pin)
LOWEST_MIDDLE = 0x7E                    # IsLegalSpot: the middle of the picture must be at least this low
LOWEST_Y = 0x74                         # LoadState puts a piece in the world with y under 74h at 74h
# sContentBlock: x, y (pixels), width, height (cells), then the cells, row by row.
BLOCK_X = 0x0
BLOCK_Y = 0x4
BLOCK_WIDTH = 0x8
BLOCK_HEIGHT = 0xC
BLOCK_CELLS = 0x10
CELL = 8                                # pixels in a cell
# CContentMap: the cells at +0Ch, 256 x 256, row by row; Read(row, column) copies one to +80010h.
MAP_CELLS = 0xC
MAP_SIDE = 0x100
MAP_CURRENT = 0x80010
NO_WALK_MATERIAL = 5                    # PathIsBlocked: material 5 blocks walking; IsLegalUnderFMapBlock refuses it
# The guard (the owner may change these).
REGION_MIN = 16                         # a region of fewer walkable cells is not a room or a way through
REACH_MIN = 256                         # the piece must touch a walkable region at least this big

SEARCH = H.SEARCH
Pin = H.Pin

PINS = [
    Pin("fm_is_legal", 0x467530, L.PINS[1].bytes.hex().upper(), SEARCH,
        "Whole CFurnitureManager::IsLegalSpot(ldwPoint) thiscall, ret 8 (the furniture span at +32h differs between "
        "builds: a wildcard the DLL reads): LookupFurnitureInfo (+3Dh), theGraphicsManager::Get (+4Bh), "
        "GetImageGrid(info +4) (+52h), GetCellRect(0, rect) (+66h), the middle's y >= 7Eh (+8Dh), the sell area "
        "(+98h), IsLegalUnderFMapBlock(the place snapped to 8, block) (+112h).", wild=((ITEM_SPAN_AT, 4),)),
    Pin("fm_move", 0x467D70, (
        "558BEC568BF180BE1490000000742C8B86109000008D961C100000C1E00603D08B450801028B450C014204FF7204FF32"
        "E88BF7FFFF8886209000005E5DC20800"
    ), SEARCH, "Whole CFurnitureManager::MoveFurniture(ldwPoint) thiscall, ret 8: while a piece is in the hand "
               "(+9014h) its x and y (+101Ch, +1020h of record +9010h) move by the point, then +9020h = "
               "IsLegalSpot(x, y) (+30h)."),
    Pin("fm_rotate", 0x466DDB, (
        "8BCE8B9C370810000053E8A608000084C00F855B01000053E8180E000083C404FF7004E8CD4103008BC8E8C6430300FF"
        "75FC8D8E509000008BD8FF75F8E8A310000084C074598BCEE8B80F0000FF8437181000008BCBE80A6901003984371810"
        "00007C0BC784371810000000000000FFB437201000008BCEFFB4371C100000E8D10600005F888620900000B001"
    ), SEARCH, "CFurnitureManager::HandleMouseDown +1BBh (the part every variant keeps): not a pet (IsPet, +0Ah); "
               "on the rotate button +9050h: PickupFurniture, the orientation +1018h one on (back to 0 past "
               "GetCellCount), then +9020h = IsLegalSpot(x, y) (+7Fh)."),
    Pin("wp_path_blocked", 0x4CE1A0, (
        "558BECFF7508B960FA5D00FF750CE80D2EF8FF8B0D70FA6500F6C1017406B0015DC20C00807D1000740632C05DC20C00"
        "8BC183E10EC1E81A83E0300BC13C0A0F94C05DC20C00"
    ), SEARCH, "Whole CWorldPath::PathIsBlocked(x, y, bool) thiscall, ret 0Ch: ContentMap.Read(y, x) (ecx +7, the "
               "call +0Eh) puts the cell at ContentMap +80010h (+15h); bit 0 blocks; else, unless the bool, "
               "material ((cell & 0Eh) | (cell >> 1Ah & 30h)) == 0Ah (material 5) blocks."),
]

FUNCTIONS = {"IS_LEGAL": "fm_is_legal"}
CALL_TARGETS = {
    "IS_LEGAL": (("fm_move", 0x30), ("fm_rotate", 0x7F)),
    "IS_PET": (("fm_rotate", 0x0A),),
    "LOOKUP_INFO": (("fm_is_legal", 0x3D), ("fm_rotate", 0x18)),
    "GRAPHICS_GET": (("fm_is_legal", 0x4B), ("fm_rotate", 0x23)),
    "GET_IMAGE_GRID": (("fm_is_legal", 0x52), ("fm_rotate", 0x2A)),
    "GET_CELL_RECT": (("fm_is_legal", 0x66),),
    "CM_READ": (("wp_path_blocked", 0x0E),),
}
GLOBALS = {"CONTENT_MAP": (("wp_path_blocked", 0x07),)}
CALL_HOOKS = {
    "CALL_MOVE_LEGAL": ("fm_move", 0x30, "IS_LEGAL"),
    "CALL_ROTATE_LEGAL": ("fm_rotate", 0x7F, "IS_LEGAL"),
}
CALL_KINDS = {"CALL_MOVE_LEGAL": "legal", "CALL_ROTATE_LEGAL": "legal"}
CORE_VALUES = {
    "IS_LEGAL": 0x467530, "IS_PET": 0x467690, "LOOKUP_INFO": 0x467C10, "GRAPHICS_GET": 0x49AFD0,
    "GET_IMAGE_GRID": 0x49B1D0, "GET_CELL_RECT": 0x47D750, "CM_READ": 0x450FC0, "CONTENT_MAP": 0x5DFA60,
}

ADDRESS_CONSTANTS = tuple(dict.fromkeys((*FUNCTIONS, *CALL_TARGETS, *GLOBALS, *CALL_HOOKS)))
CORE_ONLY_CONSTANTS = ("IMAGE_BASE",)
