"""Story / Cheat Upgrades (vf2story_b200.dll): what the DLL finds in the B200 Virtual Families 2 executable itself.

Most of the page asks the executable for everything (VF2StoryHost, work/patch_mobile_furniture_pack.py). Two features
came after the published executables, whose base object files are lost, so they are done here, in the DLL, and the
executables stay as they are:

* Marriage Candidates (the owner's item #11: Opposite sex, Same sex, Either). The store row Enable Same-Sex Marriage
  keeps one saved byte (InventoryManager + 14Ch + 2A3h), and the patcher's code in CDatingScene::GeneratePeepCandidate
  (marriage_gender) reads it: 0 gives the game's own opposite sex, anything else the head's own sex. The DLL retargets
  - the jump that ends the "head's own sex" branch (GENDER_SAME_JUMP; EAX = EDI & 1, the head's sex): with the byte at
    2 (Either) it rolls the game's own GetRandom(2) and turns EAX to the opposite sex on 1;
  - the store's call of the patcher's buy-again removal (STORE_REMOVE_CALL, the first of a purchase, asked with every
    item): for this row, one step to the next choice (0 -> 1 -> 2 -> 0), saved with the game's own SaveCurrentGame.
  The row's name and description are its two string records' overrides (the game's own localisation hook).
* Add children (the owner's item #12): the calls a spawn makes, no byte changed. Each is the game's own: the store's
  Adoption Services (adoption) names the villager manager, the Family Tree and the achievements; CVillager::Impregnate
  (impregnate) asks EmptyOffspringSlots first; spawn_child is the three-argument SpawnSpecificPeep and spawn_baby the
  twelve-argument one; add_offspring and current_family are the Family Tree's.

Each group is all or none by itself: a run that is not found exactly once, or two that do not agree, leaves the game
as it is, and the feature is off (vf2story.log says so). An executable without Cheat Upgrades never loads this DLL.
runtime/tools/gen_b200_story_sites.py proves every pin against the executables and renders the DLL's header.
"""
from __future__ import annotations


class Pin:
    """One exact run. `wild` lists the offsets of the 4-byte fields that are wildcards (a relocated address or a
    call's displacement); `skip` leading bytes are wildcards too (another companion writes its jump there)."""

    def __init__(self, name: str, hexbytes: str, wild: tuple[int, ...], note: str, skip: int = 0):
        self.name = name
        self.bytes = bytes.fromhex(hexbytes)
        self.wild = wild
        self.note = note
        self.skip = skip

    def mask(self) -> bytes:
        m = bytearray(len(self.bytes))
        m[:self.skip] = b"\x01" * self.skip
        for off in self.wild:
            m[off:off + 4] = b"\x01\x01\x01\x01"
        return bytes(m)


STATUS_MAGIC = 0x54533242               # 'B2ST'

MARRIAGE_GENDER = Pin(
    "marriage_gender",
    "803D9F8D690000750B83FF010F95C0E960FEFFFF8BC783E001E956FEFFFF",
    (2, 16, 26),
    "the patcher's code for GeneratePeepCandidate's candidate sex (a Cheat Upgrades executable only): cmp byte "
    "[the row's byte], 0; jne same; the game's own cmp edi, 1; setne al; jmp back; same: mov eax, edi; and eax, 1; "
    "jmp back.")
STORE_REMOVE = Pin(
    "store_remove",
    "8B866001000050E827B1030083C40484C07405E9A70100008B866001000050E89FA0030083C40484C07405E98F0100008B8660010000"
    "8BC82D17010000",
    (8, 20, 32, 44),
    "HandlePurchaseItem, after the price: the patcher's buy-again removal asked with the item ([esi+160h]); yes ends "
    "the purchase; then its second helper; then the store's own effects.")
BODY_TYPES = Pin(
    "body_types",
    "6A20E869C3FAFF83C404C3CCCCCCCCCC6A06E859C3FAFF83C40483C02CC3CCCC6A0CE849C3FAFF83C40483C020C3",
    (3, 19, 35),
    "CVillager::GenCommonBodyType, GenRareBodyType and GenUncommonBodyType: three calls of ldwGameState::GetRandom.")
PURCHASE_SAVE = Pin(
    "purchase_save",
    "E8ABD300008BC8E8D4E800008B4DF464890D00000000595F5E8B4DF033CD",
    (1, 8),
    "HandlePurchaseItem's end: theGameState::Get()->SaveCurrentGame().")
STRING_MANAGER_GET = Pin(
    "string_manager_get",
    "558BEC6AFF689F334F0064A1000000005051A100C6590033C5508D45F464A300000000A11000700085C0753A6A24E86D60020083C4048945"
    "F0C745FC0000000085C0741B8BC8E815FCFFFFA3100070008B4DF464890D00000000598BE55DC333C0A3100070008B4DF464890D00000000"
    "598BE55DC3",
    (6, 19, 36, 47, 71, 76, 98),
    "Whole theStringManager::Get(): asked first, so that the manager's constructor (which clears every override) has "
    "run before the DLL sets the row's two.")
MARRIAGE_PINS = (MARRIAGE_GENDER, STORE_REMOVE, BODY_TYPES, PURCHASE_SAVE, STRING_MANAGER_GET)

ADOPTION = Pin(
    "adoption",
    "6A3C6AFF6A01B978C67A00E89681040050B978C67A00E84B71040050B9F8666700E880ACFCFF6A016A0CB9A82B5B00E83252F7FF6A016A0D"
    "B9A82B5B00E82452F7FFBECE040000E9",
    (7, 12, 18, 23, 29, 34, 43, 48, 57, 62),
    "Adoption Services: SpawnSpecificPeep(1, -1, 3Ch), GetVillager, AddOffspring (Last Names retargets this call), "
    "then the achievements 0Ch and 0Dh, one more each.")
IMPREGNATE = Pin(
    "impregnate",
    "558BEC515356578BF933F6B9F8666700E85BE3F8FF8BD885DB0F8EAD020000B978C67A00E897A20000B978C67A008945FCE88AA300008B4D"
    "FC85C9740E8B89406B000083F9",
    (12, 17, 32, 37, 42, 50),
    "CVillager::Impregnate's head: ebx = FamilyTree.EmptyOffspringSlots(); none, no pregnancy (Family History writes "
    "its jump at its entry).", skip=5)
SPAWN_CHILD = Pin(
    "spawn_child",
    "558BEC6A006A006A006A006A006A006A006A006A00FF7510FF750CFF7508E8000000005DC20C00",
    (0x1F,),
    "Whole CVillagerManager::SpawnSpecificPeep(int, EGender, int) (Skin Tones retargets its one call).")
SPAWN_BABY = Pin(
    "spawn_baby",
    "558BEC56578BF9E8B4EBFFFF8BF085F67839FF753469C60CCC01008D8F70CC0100FF7530FF752CFF752803C8FF7524FF7520FF751CFF7518"
    "FF7514FF7510FF750CFF7508E8974CFFFF8BC65F5E5DC23000",
    (8, 0x45),
    "Whole CVillagerManager::SpawnSpecificPeep with twelve arguments (ret 30h): an empty household slot, then "
    "CVillager::Init; the slot, or -1.")
ADD_OFFSPRING = Pin(
    "add_offspring",
    "558BEC538BD98B430485C0747C69C0C80600008B9418F4FAFFFF8D0C1883FA067467568B750869C2D8000000578DB9F8FAFFFF6A1903F88D42"
    "018981F4FAFFFF8D86646A0000",
    (),
    "CFamilyTree::AddOffspring(CVillager const &) thiscall, ret 4, al (Up to 28 Children writes its jump at its "
    "entry).", skip=5)
CURRENT_FAMILY = Pin(
    "current_family",
    "8B410485C0741269C0C80600000540F9FFFF03C1803800750233C0C3",
    (),
    "Whole CFamilyTree::GetCurrentFamily(): the current record, or 0.")
CHILDREN_PINS = (ADOPTION, IMPREGNATE, SPAWN_CHILD, SPAWN_BABY, ADD_OFFSPRING, CURRENT_FAMILY)

PINS = MARRIAGE_PINS + CHILDREN_PINS

# Offsets in the pins (each checked by the generator against the bytes).
GENDER_FLAG = 0x02                      # marriage_gender: the row's byte (its address)
GENDER_STOCK_JUMP = 0x0F                # marriage_gender: E9 back to GeneratePeepCandidate
GENDER_SAME_JUMP = 0x19                 # marriage_gender: E9 back, the head's own sex in EAX -- retargeted
STORE_REMOVE_CALL = 0x07                # store_remove: E8, bool __cdecl removal(int item) -- retargeted
RANDOM_CALL = 0x02                      # body_types: E8 GetRandom(int) cdecl
SAVE_GET_CALL = 0x00                    # purchase_save: E8 theGameState::Get()
SAVE_CALL = 0x07                        # purchase_save: E8 theGameState::SaveCurrentGame() thiscall
ADOPT_MANAGER = 0x07                    # adoption: mov ecx, offset VillagerManager
ADOPT_SPAWN_CALL = 0x0B
ADOPT_TREE = 0x1D                       # adoption: mov ecx, offset FamilyTree
ADOPT_ACHIEVEMENT = 0x2B                # adoption: mov ecx, offset Achievement
ADOPT_PROGRESS_CALL = 0x2F              # adoption: E8 CAchievement::IncrementProgress(EAchievement, int) thiscall
IMPREGNATE_TREE = 0x0C
IMPREGNATE_EMPTY_CALL = 0x10            # impregnate: E8 CFamilyTree::EmptyOffspringSlots()

MARRIAGE_ITEM = 0x14C                   # the store row Enable Same-Sex Marriage, now Marriage Candidates
ROW_NAME_KEY = "eString_CheatUpgrade14CShortDesc"
ROW_TEXT_KEY = "eString_CheatUpgrade14CLongDesc"
FIRST_VILLAGER = 0x1CC70                # CVillagerManager: household slot 0 (spawn_baby has both numbers)
VILLAGER_SIZE = 0x1CC0C
VILLAGER_BIO = 0x6A54                   # CVillager: the bio; from it:
BIO_GENDER = 0x04                       #   0 male, 1 female
BIO_NAME_SEED = 0x0C
BIO_NAME = 0x10                         #   25 bytes, the last its end
BIO_HEAD = 0x2C
BIO_BODY = 0x30
VILLAGER_ACTIVE = 0x1BB84
RECORD_PARENT_A = 0x04                  # the Family Tree's current record: its two parents' places
RECORD_PARENT_B = 0xDC
PEEP_VALID = 0x1A                       #   filled in
PEEP_SLOT = 0x28                        #   the household slot, -1 once gone
RECORD_KEY = 0x04                       # theStringManager's records: {id, key*, text*, override*}
RECORD_OVERRIDE = 0x0C
