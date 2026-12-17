"""Last Names: every site in the B200 Virtual Families 2 executable (core variant) that vf2lastnames_b200.dll uses.

The companion DLL gives each new family member their last name as the game makes them (src/vf2_last_names.py has
the rules; docs/LAST_NAMES.md the design). Like every B200 companion it holds NO game address: each pin is the exact
bytes of the B200 link output (core variant) of one game function or of the run around a call the DLL retargets,
with wildcards where a relocated field, a call/jmp rel32 displacement or another companion's entry hook sits; the
DLL finds every pin in the live image exactly once and derives each address from where it was found.
runtime/tools/gen_b200_lastnames_sites.py proves every pin and derivation with capstone + pefile and renders the C
header the DLL is built from.

Where the game makes a person, and the call the DLL retargets there (each traced in the core executable):

* a BIRTH: CVillager::Impregnate (this = the mother, edi through the whole function) spawns each baby with a rolled
  first name (CVillagerManager::SpawnSpecificPeep, then the copy for a twin or a triplet) and records it at once in
  the Family Tree: its three calls of CFamilyTree::AddOffspring (+188h, +23Fh, +2A9h). The baby is the argument;
  the handler gives it its last name before the call, so the Family Tree, Up to 28 Children's record and every
  log see the whole name. The father is the current record's other parent whose head and body Impregnate stored
  on the mother (+6AF0h / +6AECh) just before.
* a MARRIED-IN SPOUSE: CDatingScene's accepted marriage copies the typed name into the partner (strncpy +6A64h,
  19h) and then calls CFamilyTree::UpdateParents(esi, edi) (+3Dh of ds_marry, its only call); the one of the two
  who is not the record's parent 1 is the spouse.
* a FOUNDER: CAdoptionScene::HandleMessage's Accept copies the typed name into the villager and calls
  CFamilyTree::StartFamilyTree(villager) for a new family (+146h). Next Generation (+16Ch, the heir, a child of the
  family) is NOT a new person and is not hooked.
* an ADOPTED CHILD: the AddOffspring calls of The Little Visitor 1 and 2 (+2Ah) and Adoption Services (+21h).
* REVIVE brings back a family member with the record they died with (vf2revive_b200.dll): their name with it.
  Nothing is hooked there.

The Family History DLL (vf2history_b200.dll) retargets the marriage, new-family and adoption calls too. The
executable's loader loads this DLL AFTER it, so this DLL finds those calls already going to the Family History
handlers: a hooked call may go to the stock function or to a handler outside the executable, and this DLL chains
to whichever it finds (the Family History DLL, loaded first, requires the stock target and would refuse
otherwise). Up to 28 Children writes a 5-byte jmp at AddOffspring's entry: that pin skips its first five bytes.
Every function pin is SEARCHED for (never found through a call another companion may have retargeted).
"""
from __future__ import annotations

import b200_history_sites as H

IMAGE_BASE = H.IMAGE_BASE
PATCHER_FOLDER = H.PATCHER_FOLDER
DLL_NAME = "vf2lastnames_b200.dll"
INI_NAME = "vf2lastnames.ini"
INI_KEY = "LastNames"
STARTUP_EXPORT = "B200LastNames_Startup"
STATUS_EXPORT = "B200LastNames_Status"
STATUS_MAGIC = 0x4E4C3242               # 'B2LN'

# Layout constants (the same game structures the Family History DLL reads; each proved there).
FAMILY_RECORD_SIZE = H.FAMILY_RECORD_SIZE
FAMILY_RECORD_BASE = H.FAMILY_RECORD_BASE
TREE_GENERATIONS_FIELD = H.TREE_GENERATIONS_FIELD
TREE_GENERATIONS = H.TREE_GENERATIONS
RECORD_PARENT1 = H.RECORD_PARENT1
RECORD_PARENT2 = H.RECORD_PARENT2
RECORD_CHILD_COUNT = H.RECORD_CHILD_COUNT
RECORD_CHILDREN = H.RECORD_CHILDREN
TREE_CHILDREN = H.TREE_CHILDREN
PEEP_RECORD_SIZE = H.PEEP_RECORD_SIZE
PEEP_VALID = H.PEEP_VALID
PEEP_GENDER = H.PEEP_GENDER
PEEP_HEAD = H.PEEP_HEAD
PEEP_BODY = H.PEEP_BODY
PEEP_SLOT = H.PEEP_SLOT
VILLAGER_SLOT = H.VILLAGER_SLOT
VILLAGER_GENDER = H.VILLAGER_GENDER
VILLAGER_NAME = H.VILLAGER_NAME
VILLAGER_NAME_LEN = H.VILLAGER_NAME_LEN
VILLAGER_HEAD = H.VILLAGER_HEAD
VILLAGER_BODY = H.VILLAGER_BODY
VILLAGER_FATHER_HEAD = H.VILLAGER_FATHER_HEAD
VILLAGER_FATHER_BODY = H.VILLAGER_FATHER_BODY
# Number Duplicate Names Automatically (docs/NUMBER_NAMES.md): everyone else living at home, read from the household
# array the baby is in (layout only: no address; each proved by the Family History DLL's sites).
VILLAGER_STRIDE = H.VILLAGER_STRIDE
HOUSEHOLD_SLOTS = H.HOUSEHOLD_SLOTS
VILLAGER_ACTIVE = H.VILLAGER_ACTIVE
VILLAGER_LEFT_HOME = H.VILLAGER_LEFT_HOME
VILLAGER_HEALTH = H.VILLAGER_HEALTH
GAME_STATE_SLOT = H.GAME_STATE_SLOT
LDW_PATH_VSLOT = H.LDW_PATH_VSLOT
NAME_ROOM = 18                          # the bytes a name keeps (src/vf2_last_names.ROOM)

SEARCH = H.SEARCH
Pin = H.Pin
KIDS_HOOKED = H.KIDS_HOOKED
_HP = {p.name: p for p in H.PINS}


def _searched(name: str, skip: int = 0) -> Pin:
    """The Family History pin of that name, searched for here (never found through a call)."""
    p = _HP[name]
    return Pin(p.name, p.va, p.bytes.hex(), SEARCH, p.note, skip=skip or p.skip, wild=p.wild)


PINS = [
    Pin("imp_add1", 0x4BBA96, "69F60CCC0100B9083066008D86003C720050E853BBF9FFC68684F77300008B750883BF1C6B000001",
        SEARCH, "CVillager::Impregnate +176h: the first baby (esi = its slot) recorded: AddOffspring(baby) (+12h), "
                "then its pending flag cleared; then esi = [ebp+8] and the babies-expected test (+6B1Ch, 1)."),
    Pin("imp_add2", 0x4BBB4D, "69F00CCC0100B9083066008D9E003C720053E89CBAF9FFC68684F773000083BF1C6B000002",
        SEARCH, "Impregnate +22Dh: the second baby (eax = its slot) recorded: AddOffspring(ebx) (+12h); then the "
                "babies-expected test against 2."),
    Pin("imp_add3", 0x4BBBB7, "69F00CCC0100B9083066008D86003C720050E832BAF9FFC68684F77300008B871C6B00000105D02F6800",
        SEARCH, "Impregnate +297h: the third baby recorded: AddOffspring(eax) (+12h); then GameStats babies += the "
                "babies expected."),
    _searched("ft_add_offspring", skip=KIDS_HOOKED),
    _searched("ds_marry"),
    _searched("ft_update_parents"),
    _searched("ad_handle_message"),
    _searched("ft_start_family_tree"),
    _searched("ev_little_visitor1"),
    _searched("ev_little_visitor2"),
    _searched("st_adoption"),
    _searched("gs_get"),
    _searched("gs_ctor"),
]

FUNCTIONS = {
    "FT_ADD_OFFSPRING": "ft_add_offspring",
    "FT_UPDATE_PARENTS": "ft_update_parents",
    "FT_START_FAMILY_TREE": "ft_start_family_tree",
}
GLOBALS = {
    "FAMILY_TREE": ("ad_handle_message", 0x13F),
    "GAME_STATE_INSTANCE": ("gs_get", 0x24),
    "GS_VTABLE": ("gs_ctor", 0x3A),
}
GLOBAL_ALSO = {
    "FAMILY_TREE": (("imp_add1", 0x07), ("imp_add2", 0x07), ("imp_add3", 0x07), ("ds_marry", 0x39),
                    ("ev_little_visitor1", 0x26), ("ev_little_visitor2", 0x26), ("st_adoption", 0x1D)),
}
CORE_VALUES = {
    "FAMILY_TREE": H.CORE_VALUES["FAMILY_TREE"],
    "GAME_STATE_INSTANCE": H.CORE_VALUES["GAME_STATE_INSTANCE"],
    "GS_VTABLE": H.CORE_VALUES["GS_VTABLE"],
}
CORE_MAKE_GAME_STATE_PATH = H.CORE_MAKE_GAME_STATE_PATH

# The calls the DLL retargets: name -> (pin, offset of the E8 byte, the function the core variant calls there).
CALL_HOOKS = {
    "CALL_BIRTH1": ("imp_add1", 0x12, "FT_ADD_OFFSPRING"),
    "CALL_BIRTH2": ("imp_add2", 0x12, "FT_ADD_OFFSPRING"),
    "CALL_BIRTH3": ("imp_add3", 0x12, "FT_ADD_OFFSPRING"),
    "CALL_MARRIAGE": ("ds_marry", 0x3D, "FT_UPDATE_PARENTS"),
    "CALL_NEW_FAMILY": ("ad_handle_message", 0x146, "FT_START_FAMILY_TREE"),
    "CALL_LITTLE_VISITOR1": ("ev_little_visitor1", 0x2A, "FT_ADD_OFFSPRING"),
    "CALL_LITTLE_VISITOR2": ("ev_little_visitor2", 0x2A, "FT_ADD_OFFSPRING"),
    "CALL_ADOPTION": ("st_adoption", 0x21, "FT_ADD_OFFSPRING"),
}
# What each hooked call is (the handler the DLL puts there): a birth (the mother in edi), a marriage, a founder or
# an arrival.
CALL_KINDS = {
    "CALL_BIRTH1": "birth", "CALL_BIRTH2": "birth", "CALL_BIRTH3": "birth",
    "CALL_MARRIAGE": "marriage", "CALL_NEW_FAMILY": "founder",
    "CALL_LITTLE_VISITOR1": "arrival", "CALL_LITTLE_VISITOR2": "arrival", "CALL_ADOPTION": "arrival",
}
CALLS = ()
ENTRY_HOOKS: dict = {}

ADDRESS_CONSTANTS = tuple(FUNCTIONS) + tuple(GLOBALS) + tuple(CALL_HOOKS)
CORE_ONLY_CONSTANTS = ("IMAGE_BASE", "CORE_MAKE_GAME_STATE_PATH", "KIDS_HOOKED")
