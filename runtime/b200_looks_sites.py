"""Change Sex and Gender Presentation, Original Looks: every site in the B209 Virtual Families 2 executable (core
variant) the two companion DLLs rely on (vf2gender_b200.dll, vf2origlook_b200.dll; runtime/native/b200looks).

Neither DLL holds a game address. Each finds these pinned runs in the live image (runtime/tools/gen_b200_looks_sites.py
proves them on the core variant and renders runtime/native/b200looks/b200looks_sites.h) and installs nothing unless
every pin is found exactly once.

Original Looks reads the family (the villager manager, the Family Tree, theGameState's slot and save path) and writes
nothing to the game but the two rename calls below (and Reset to original's look). Change Sex and Gender Presentation writes the villager's sex field (Change sex) and the current
generation's Family Tree entries of that person (peep sex), and splices the three draws that read the sex:

* DrawVillager's look (the scene's villagers): `cmp [esi+ebx+236C8h], eax` (eax 0; esi+ebx+1CC70h is the villager),
  then `setne al`: the sex picks the head and body sheets. The same run holds the old-head test `cmp
  [esi+ebx+236C4h], 384h` (age 900 units = 45 years: the grey-haired head).
* DrawDetailVillager (the Details screen, the Family Tree's living portraits and the other screens that call it):
  `cmp [edi+6A58h], ebx` (ebx 0), then `setne bl`.
* The Random Event picture's villager: `cmp [ebx+6A58h], eax` (eax 0), then `setne al`.

Each splice replaces the 7- or 6-byte cmp with a jmp to the DLL's stub, which asks for the DRAWN sex (the other value
while the person's gender presentation is on) and makes the same compare against it, then jumps back to the next
instruction: every register as it was, the flags as the stock compare leaves them for the setcc that follows. Nothing
else reads the drawn sex: conception, text, pronouns, actions, marriage candidates and statistics read the field.

Both DLLs follow a rename on the Details screen (the files key each person by their stored name, and the whole file by
the founder's): theVillagerScene's two calls of CFamilyTree::ChangeName (the name typed in the Details box, from
HandleMessage and from UpdateSelection; the calls Family History and Skin Tones retarget too) are retargeted, at the
first tick, to a handler that notes who is renamed and calls what the call called before (the stock ChangeName, or
another companion's handler outside the executable, chained). The game copies the new name in after ChangeName
returns; the next tick carries that person's entry, and the founder key when generation 1's first parent's stored name
changed with it, to the new name.
"""
from __future__ import annotations

from b200_skin_sites import (HEX_ft_change_name, HEX_gs_get, HEX_impregnate, HEX_vs_rename_message,
                             HEX_vs_rename_selection)

# The family (the same layout Family History and Skin Tones prove).
FAMILY_RECORD_BASE = 0x6C0               # Record(g) = tree + g * size - base
FAMILY_RECORD_SIZE = 0x6C8
TREE_GENERATIONS_FIELD = 0x04
TREE_GENERATIONS = 30
RECORD_PARENT1 = 0x04
RECORD_PARENT2 = 0xDC
RECORD_CHILD_COUNT = 0x1B4
RECORD_CHILDREN = 0x1B8
TREE_CHILDREN = 6
PEEP_RECORD_SIZE = 0xD8
PEEP_VALID = 0x1A
PEEP_GENDER = 0x1C
PEEP_HEAD = 0x20
PEEP_BODY = 0x24
PEEP_SLOT = 0x28
VILLAGER_ARRAY_OFFSET = 0x1CC70
VILLAGER_STRIDE = 0x1CC0C
HOUSEHOLD_SLOTS = 30
VILLAGER_ACTIVE = 0x1BB84
VILLAGER_AGE = 0x6A54
VILLAGER_GENDER = 0x6A58                 # 0 male, 1 female
VILLAGER_NAME = 0x6A64
VILLAGER_NAME_LEN = 25
VILLAGER_HEAD = 0x6A80
VILLAGER_BODY = 0x6A84
VILLAGER_PREGNANT = 0x6B18
GAME_STATE_SLOT = 0x25B20
LDW_PATH_VSLOT = 0x0C                    # theGameState vtable +0Ch: MakeGameStatePath(slot)


class Pin:
    """One exact run of the core executable, found by searching the executable sections (exactly once).

    skip:   leading bytes that are wildcards because another companion DLL writes its 5-byte jmp there.
    splice: (offset, length) of the instruction this DLL replaces, or None.
    wild:   (offset, length) runs that are wildcards because another companion DLL splices them (Head Look).
    """

    def __init__(self, name, va, hexbytes, note, skip=0, splice=None, wild=()):
        self.name = name
        self.va = va
        self.bytes = bytes.fromhex("".join(hexbytes) if isinstance(hexbytes, tuple) else hexbytes)
        self.note = note
        self.skip = skip
        self.splice = splice
        self.wild = wild


# Head Look (vf2headlook_b200.dll, runtime/b200_headlook_sites.py) splices DrawVillager's old-head test, the 11 bytes
# `cmp [esi+ebx+236C4h], 384h` at dv_sex +2Bh: a wildcard here, so these DLLs resolve whichever starts first. Neither
# DLL writes there; each still checks its own splice holds the stock compare before it writes.
DV_OLD_HEAD_TEST = (0x2B, 11)


COMPANION_HOOKED = 5          # Family History's entry jmp on CVillager::Impregnate

HEX_dv_sex = (
    "894DE02BBC1EE88703008945BC33C039841EC8360200897DD00F95C08945E48B841EF43602008945E833C081BC1EC436"
    "0200840300000F4DC2"
)
HEX_detail_sex = "8B87806A000033DB399F586A00008BB7846A0000F30F1145EC0F95C3"
HEX_event_sex = "F30F104514F30F5905F05D4F008945F033C03983586A00008BB3846A00000F95C0"

PINS = [
    Pin("gs_get", 0x499720, HEX_gs_get, "theGameState::Get(): the singleton's instance pointer (+24h)."),
    Pin("impregnate", 0x4BC230, HEX_impregnate,
        "CVillager::Impregnate head: the Family Tree (+0Ch) and the villager manager (+20h).", skip=COMPANION_HOOKED),
    Pin("dv_sex", 0x4C5DEE, HEX_dv_sex,
        "DrawVillager: the sex compare (+0Fh, 7 bytes: cmp [esi+ebx+236C8h], eax) before setne al; the old-head "
        "test at +2Bh is a wildcard (Head Look splices it).", splice=(0x0F, 7), wild=(DV_OLD_HEAD_TEST,)),
    Pin("detail_sex", 0x4BBD9D, HEX_detail_sex,
        "DrawDetailVillager: the sex compare (+08h, 6 bytes: cmp [edi+6A58h], ebx) before setne bl.", splice=(0x08, 6)),
    Pin("event_sex", 0x4BBFDA, HEX_event_sex,
        "The Random Event picture's villager: the sex compare (+12h, 6 bytes: cmp [ebx+6A58h], eax) before setne al.",
        splice=(0x12, 6)),
    Pin("vs_rename_message", 0x4AAB72, HEX_vs_rename_message,
        "theVillagerScene::HandleMessage: a name typed in the Details box goes to CFamilyTree::ChangeName (villager "
        "edi, text) at +10h. Family History and Skin Tones retarget this call too."),
    Pin("vs_rename_selection", 0x4AB2ED, HEX_vs_rename_selection,
        "theVillagerScene::UpdateSelection: the same at +10h (villager esi)."),
    Pin("ft_change_name", 0x457700, HEX_ft_change_name,
        "CFamilyTree::ChangeName(CVillager &, char const *) head; thiscall, ret 8. Up to 28 Children hooks its entry.",
        skip=COMPANION_HOOKED),
]

# The retargeted calls: (pin, offset of the E8): each calls ft_change_name in the stock executable.
RENAME_CALLS = (("vs_rename_message", 0x10), ("vs_rename_selection", 0x10))
RENAME_FUNCTION = "ft_change_name"

# Each splice's stock instruction, exactly (the stub repeats it against the drawn sex). The stub's own code is written
# for these registers, so the generator proves the bytes.
SPLICE_BYTES = {
    "dv_sex": bytes.fromhex("39841EC8360200"),     # cmp [esi+ebx+236C8h], eax
    "detail_sex": bytes.fromhex("399F586A0000"),   # cmp [edi+6A58h], ebx
    "event_sex": bytes.fromhex("3983586A0000"),    # cmp [ebx+6A58h], eax
}
# DrawVillager's villager: esi + ebx + this (the compare's own displacement minus the sex field's offset).
DV_VILLAGER_DISP = 0x236C8 - VILLAGER_GENDER

GLOBALS = {
    "FAMILY_TREE": ("impregnate", 0x0C),
    "VILLAGER_MANAGER": ("impregnate", 0x20),
    "GAME_STATE_INSTANCE": ("gs_get", 0x24),
}
CORE_VALUES = {
    "FAMILY_TREE": 0x664088,
    "VILLAGER_MANAGER": 0x708038,
    "GAME_STATE_INSTANCE": 0x686B08,
}

LAYOUT = {
    "FAMILY_RECORD_BASE": FAMILY_RECORD_BASE, "FAMILY_RECORD_SIZE": FAMILY_RECORD_SIZE,
    "TREE_GENERATIONS_FIELD": TREE_GENERATIONS_FIELD, "TREE_GENERATIONS": TREE_GENERATIONS,
    "RECORD_PARENT1": RECORD_PARENT1, "RECORD_PARENT2": RECORD_PARENT2, "RECORD_CHILD_COUNT": RECORD_CHILD_COUNT,
    "RECORD_CHILDREN": RECORD_CHILDREN, "TREE_CHILDREN": TREE_CHILDREN, "PEEP_RECORD_SIZE": PEEP_RECORD_SIZE,
    "PEEP_VALID": PEEP_VALID, "PEEP_GENDER": PEEP_GENDER, "PEEP_HEAD": PEEP_HEAD, "PEEP_BODY": PEEP_BODY,
    "PEEP_SLOT": PEEP_SLOT, "VILLAGER_ARRAY_OFFSET": VILLAGER_ARRAY_OFFSET, "VILLAGER_STRIDE": VILLAGER_STRIDE,
    "HOUSEHOLD_SLOTS": HOUSEHOLD_SLOTS, "VILLAGER_ACTIVE": VILLAGER_ACTIVE, "VILLAGER_AGE": VILLAGER_AGE,
    "VILLAGER_GENDER": VILLAGER_GENDER, "VILLAGER_NAME": VILLAGER_NAME, "VILLAGER_NAME_LEN": VILLAGER_NAME_LEN,
    "VILLAGER_HEAD": VILLAGER_HEAD, "VILLAGER_BODY": VILLAGER_BODY, "VILLAGER_PREGNANT": VILLAGER_PREGNANT,
    "GAME_STATE_SLOT": GAME_STATE_SLOT, "LDW_PATH_VSLOT": LDW_PATH_VSLOT, "DV_VILLAGER_DISP": DV_VILLAGER_DISP,
}
