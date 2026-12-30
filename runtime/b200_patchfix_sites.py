"""Five fixes in the patcher's own code of the B200 Virtual Families 2 executable that companion DLLs make in memory.

The published executables' base object files are lost, so the generator (work/patch_mobile_furniture_pack.py) can no
longer relink them; each fix but the last retargets calls the patcher's code already makes:

* FULL_TRAY (vf2outfits_b200.dll): the store asked whether the storage tray is full only for the stock tray items, so an
  added outfit or hairstyle was paid for and lost. For those rows the count the click asks for answers 0 while
  the tray is full, and the refusal's line is the game's own "tray is full".
* DROPS (vf2outfits_b200.dll): a drop on the Exercise Bike, the Home Gym, yoga equipment or a ping-pong table called the
  behavior's handler directly, so the villager kept their PREVIOUS behavior's id and praise trained and restarted that
  one. The five calls start the behavior through CVillager::NewBehavior, as the computer's drop beside them does.
* PREPARERS (vf2outfits_b200.dll): a spa lounger took its share of the autonomous draw with every one of them taken, and
  someone interrupted while preparing a picnic or patio drinks still counted as preparing (these actions never go
  through NewBehavior), so nobody else could start. The draw counts a FREE lounger only, and whoever is dropped or starts
  one of these actions is taken off the two lists of preparers.
* REVIVE_CHILD (vf2kids_b200.dll): Revive of a dead child 7 to 28 took another of the 28 places (refused with none left);
  they now get their own entry back.
* COLLECT_TEXT (vf2outfits_b200.dll): picking up a collectible the family already has shows the game's own line 79Bh,
  "Collecting an item for the scientists", left over from Virtual Villagers; it says "Collecting another item". The
  line's record gets the words as its override (theStringManager's own hook, b200_translations_sites); no code changes,
  and a translation of the line, set later, takes the override's place.

Each group is all or none by itself: a run that is not found exactly once leaves the game as it is (the DLL's log says
so). runtime/tools/gen_b200_patchfix_sites.py proves the bytes and renders runtime/native/common/b200patchfix_sites.h.
"""
from __future__ import annotations

from b200_story_sites import Pin

STORE_REFUSAL = Pin(
    "store_refusal",
    "B9F8D67200E8F1FE010084C00F85B2000000B8C3060000E9960000003D11010000751A6A0157E8E065FEFF8BC8E8F938FEFF84C07507B8"
    "0A000000EB7581BF60010000130100007515B9E0357C00E8C8ED040084C07507B82D070000EB54FFB760010000B900E76A00E87DFDFDFF"
    "8B976001000085C075198D82F4FEFFFFBA020000003BD01BC083E0FC05C5060000EB2181FAAD0100007C2B813D9C3C6A00000200007C1F"
    "81FA320300007D17B8020000008BCB50E8E1CE01008985B8FEFFFF85C0",
    (1, 6, 14, 39, 46, 74, 79, 101, 106, 155, 182),
    "CScrollingStoreScene::HandleMouse, a click on Buy: ToolTray.IsSlotAvailable (ids below E1h only; the line "
    "6C3h, the tray is full), the special rows, then every other row: GetNumAvailable([edi+160h]), 0 -> the line "
    "6C1h or 6C5h; every line goes through one GetString, the store in edi.")
REVIVE_ROOM = Pin(
    "revive_room",
    "837E28FF750A33C08BDE89442414EB24B9F8C36800E8AD5CF9FF33C985C00F9FC18D0C4DFFFFFFFF894C241485C00F8E8A020000",
    (17, 22, 48),
    "VF2ReviveBringBack (the patcher's; the person to revive in ebp): not one of the six children's own entry, so "
    "FamilyTree.EmptyOffspringSlots() decides whether there is room for a child.")
REVIVE_ADD = Pin(
    "revive_add",
    "83F801751F57B9F8C36800E8D357F9FF84C07591888784BB01005F5E5D32C05B83C410C3",
    (7, 12),
    "the same function: FamilyTree.AddOffspring(the revived child); refused, the spawn is undone.")
DROP_HEAD = Pin(
    "drop_head",
    "81EC8C000000A1C0595C0033C489842488000000535556578BBC24A00000008D4424188BE98BCF50E843E501008B74241CB9982C6A008B"
    "5C241883EE0A565389742424E8F866FBFF",
    (7, 41, 50, 68),
    "theMainScene::VF2HandleDropOnMobileFurniture(CVillager &) (the patcher's): its first call is "
    "villager.FeetPos().")
DROP_ADDED = Pin(
    "drop_added",
    "81FE2C03000075236A02E8E33FFCFF83C4045785C0740AE8B6B60100E9A9040000E8DCB60100E99F04000081FE2D030000750B57E829B7"
    "0100E98C04000081FE200200000F847A04000081FE2A0300000F846E04000081FE2E0300000F845A04000081FE310300000F844E040000"
    "578BCDE88CCCFEFF84C0743A83BFA0BB01005A0F85460400006A02E8643FFCFF83C40485C00F84340400008D442413C644241300506814"
    "0100008BCFE873390200E919040000",
    (11, 24, 29, 34, 39, 53, 58, 70, 82, 94, 106, 114, 131, 138, 149, 171, 176),
    "the same function: the item under the villager against the added furniture (32Ch Exercise Bike, 32Dh Home "
    "Gym, 220h / 32Ah yoga equipment, 32Eh / 331h ping-pong tables), its handlers called directly; the computer's "
    "drop starts its behavior through CVillager::NewBehavior.")
DROP_TAIL = Pin(
    "drop_tail",
    "57E83B17000083C404EB1357E870B40100EB0657E828D0010083C404B0018B8C24980000005F5E5D5B33CCE821180300",
    (2, 13, 21, 44),
    "the same function's end: the ping-pong and yoga handlers.")
AUTO_SPA = Pin(
    "auto_spa",
    "8B86286B0000B9982C6A008BBE006B00008BAE546A0000894424188B862C6B00008944241C8B86346B0000682F030000897C242C894424"
    "18E88D10FBFF84C075186830030000B9982C6A00E87A10FBFFC64424100084C07405C64424100183FF14",
    (7, 57, 71, 76),
    "VF2TryStartMobileFurnitureAutonomous(CVillager &, unsigned) (the patcher's): the villager (esi), then "
    "FurnitureManager.IsInWorld(32Fh) || IsInWorld(330h), the spa lounger's place in the draw.")
AUTO_PICNIC = Pin(
    "auto_picnic",
    "84C07432E807DBFFFF84C0752968E0E07200E8B9ADFFFF83C40484C075186897000000B9508E6000E8F3A6F9FFC64424120184C07505C6"
    "44241200",
    (5, 14, 19, 36, 41),
    "the same function: no picnic is out and nobody prepares one (the list of picnic preparers).")
AUTO_PATIO = Pin(
    "auto_patio",
    "807C2411007439807C2410007432E882D9FFFF84C0752968E0DE7200E8C4ACFFFF83C40484C075186898000000B9508E6000E8FEA5F9FF"
    "C64424100184C07505C644241000",
    (15, 24, 29, 46, 51),
    "the same function: no patio drinks are out and nobody prepares them (the list of drinks preparers).")
AUTO_ROLL = Pin(
    "auto_roll",
    "85C90F84FC0000008BBC24300100008D043950E88EEEFBFF83C4043BC70F82E10000002BC733C9807C0C2C00740D8D14498B7CD4443BC7"
    "72312BC74183F90A72E6",
    (4, 20, 31),
    "the same function: GetRandom(stock weight + the added furniture's weight); below the stock weight (edi) the "
    "game's own choice goes on, else one of these actions starts.")
SPA_FREE = Pin(
    "spa_free",
    "83EC28A1C0595C0033C48944242453558B6C2434565781BD546A0000680100000F8CA00100008B359C3C6A008974241085F60F888E0100"
    "0081FE000200000F8F8201000033DB3BDE0F8D7801000066908BFBC1E706F687AC3C6A00010F845B0100008B87A03C6A003D2F03000074"
    "0B3D300300000F85430100006A005355E8ED18000083C40C84C00F852F01000033F68B0CF52802730085C974243BCD74208B04F52C0273"
    "003B87A43C6A00751151E88C19000083C40485C00F89FA0000004683FE1E7CCB",
    (4, 34, 40, 52, 64, 74, 87, 94, 100, 118, 127, 138, 147, 162, 168, 176, 187),
    "VF2HandleMobileSpaLoungerReceiving(CVillager &) (the patcher's): the first spa lounger nobody receives a "
    "treatment on or walks to: the furniture records, the occupant test and the 30 claims.")

STRING_SCAN = Pin(
    "string_scan",
    "B8B8C0580033C93910740E4183C01081F9E80D000072F033C0890495180070004281FAF30F00007CD7",
    (1, 17, 28, 35),
    "theStringManager's constructor (b200_translations_sites string_table_scan): every line's record by its id.")
STRING_GET = Pin(
    "string_get",
    "558BEC6AFF689F334F0064A1000000005051A100C6590033C5508D45F464A300000000A11000700085C0753A6A24E86D60020083C40489"
    "45F0C745FC0000000085C0741B8BC8E815FCFFFFA3100070008B4DF464890D00000000598BE55DC333C0A3100070008B4DF464890D0000"
    "0000598BE55DC3",
    (6, 19, 36, 47, 71, 76, 98),
    "theStringManager::Get() (string_manager_get): the first call builds the manager, whose constructor clears the "
    "overrides.")

FULL_TRAY = (STORE_REFUSAL,)
DROPS = (DROP_ADDED, DROP_TAIL)                         # only an executable with the furniture behaviors has them
PREPARERS = (DROP_HEAD, AUTO_SPA, AUTO_PICNIC, AUTO_PATIO, AUTO_ROLL, SPA_FREE)
REVIVE_CHILD = (REVIVE_ROOM, REVIVE_ADD)
COLLECT_TEXT = (STRING_SCAN, STRING_GET)
GROUPS = {"full_tray": FULL_TRAY, "drops": DROPS, "preparers": PREPARERS, "revive_child": REVIVE_CHILD,
          "collect_text": COLLECT_TEXT}
PINS = FULL_TRAY + DROPS + PREPARERS + REVIVE_CHILD + COLLECT_TEXT

# Offsets in the pins: E8 calls (their first byte), jumps' and addresses' fields. The generator checks each.
REFUSAL_TRAY = 0x01                     # store_refusal: mov ecx, offset ToolTray
REFUSAL_SLOT_CALL = 0x05                # CToolTray::IsSlotAvailable() thiscall, al
REFUSAL_COUNT_CALL = 0x69               # CInventoryManager::GetNumAvailable(item) thiscall, ret 4 -- retargeted
REFUSAL_LINE_CALL = 0xB5                # theStringManager::GetString(id) thiscall, ret 4 -- retargeted
DROP_BIKE_RUN_CALL = 0x17               # drop_added: void __cdecl handler(CVillager &) -- the five are retargeted
DROP_BIKE_WALK_CALL = 0x21
DROP_GYM_CALL = 0x34
DROP_YOGA_JUMP = 0x46                   # drop_added: je rel32's field, to drop_tail's push before the yoga call
DROP_PING_JUMP = 0x5E                   # ... and to the one before the ping-pong call
DROP_NEW_BEHAVIOR_CALL = 0xAA           # CVillager::NewBehavior(EBehavior, SBehaviorData &) thiscall, ret 8
TAIL_PING_CALL = 0x0C                   # drop_tail
TAIL_YOGA_CALL = 0x14
HEAD_FEET_CALL = 0x28                   # drop_head: CVillager::FeetPos(ldwPoint *) thiscall -- retargeted
SPA_FIRST_CALL = 0x38                   # auto_spa: CFurnitureManager::IsInWorld(item) thiscall, ret 4 -- both retargeted
SPA_SECOND_CALL = 0x4B
PICNIC_LIST = 0x0E                      # auto_picnic: push offset the picnic preparers
PATIO_LIST = 0x18                       # auto_patio: push offset the drinks preparers
ROLL_CALL = 0x13                        # auto_roll: ldwGameState::GetRandom(int) cdecl -- retargeted
FREE_COUNT = 0x28                       # spa_free: mov esi, [the number of furniture records]
FREE_ITEM = 0x64                        # mov eax, [edi + the records' item id]
FREE_FLAGS = 0x57                       # test byte [edi + the records' flags], 1
FREE_HANDLE = 0xA8                      # cmp eax, [edi + the records' handle]
FREE_CLAIMS = 0x93                      # mov ecx, [esi*8 + the claims: villager, lounger handle]
FREE_OCCUPANT_CALL = 0x7E               # bool __cdecl occupied(CVillager &, int record, CVillager **)
FREE_WALKER_CALL = 0xAF                 # int __cdecl the treatment a walker is on the way to, -1 for none
REVIVE_ROOM_CALL = 0x15                 # CFamilyTree::EmptyOffspringSlots() thiscall -- retargeted
REVIVE_ADD_CALL = 0x0B                  # CFamilyTree::AddOffspring(CVillager const &) thiscall, ret 4 -- retargeted

# The added tray rows (work/patch_mobile_furniture_pack.py OUTFIT_STORE_*, HEAD_STORE_*; a test compares them).
OUTFIT_FEMALE_ITEM = 0x400
OUTFIT_MALE_ITEM = 0x440
OUTFIT_ITEMS = 54
HEAD_FEMALE_ITEM = 0x480
HEAD_MALE_ITEM = 0x4C0
HEAD_ITEMS = 50
LINE_NOT_AVAILABLE = 0x6C1              # the game's lines: none left, and the tray is full
LINE_TRAY_FULL = 0x6C3
STORE_ITEM = 0x160                      # the store scene: the row's item
# The patcher's behaviors (ADDED_FURNITURE_BEHAVIORS; the generator checks the executable registers these handlers)
BEHAVIOR_BIKE_WALK = 0xB1
BEHAVIOR_BIKE_RUN = 0xB2
BEHAVIOR_GYM = 0xB3
BEHAVIOR_YOGA = 0xB4
BEHAVIOR_PING = 0xB8
SPA_INVISIBLE_ITEM = 0x32F
SPA_ITEM = 0x330
RECORD_SIZE = 0x40                      # a furniture record
RECORDS_MOST = 0x200
SPA_CLAIMS = 30
PREPARER_COUNT = 32                     # a preparer: the villager, then three numbers
PREPARER_SIZE = 0x10
SCAN_INDEX = 0x1C                       # string_scan: mov [edx*4 + the records by id], eax
SCAN_MAX_ID = 0x23                      # ... cmp edx, one past the last id
COLLECT_AGAIN_LINE = 0x79B              # eSayPickingOldCollectable, "Collecting an item for the scientists"
CANDIDATE_SEX = 0x0C                    # VF2ReviveCandidate (b200revive.cpp B200ReviveCandidate)
CANDIDATE_HEAD = 0x10
CANDIDATE_BODY = 0x14
CANDIDATE_NAME = 0x18
