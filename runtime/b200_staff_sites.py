"""Last Names for the Maid and the Gardener: the one game site vf2lastnames_b200.dll hooks for them.

The owner (2026-12-07): "and the maid and gardener should have last names too (random)".

THE GAME.  The On Call Maid and the Gardening Service visit as temporary villagers that the save's family never
holds: CVillagerManager::SpawnTempWorkersDoing(behavior) makes them each visit. For the Maid's behavior (191h) it
fills villager slot 23h, for the Gardener's (192h) slot 24h (any other behavior: five workers in slots 1Eh..22h).
It calls CVillager::Init(-1, sex = (slot == 23h), age 17Ch + rand(200), NULL, NULL, 0, 0, 0, 0, 0, 5A0h + rand(100),
5F6h + rand(100), false) with ecx = the villager and esi = the slot, at +9Ah; Init rolls a first name
(CVillagerBio::SetRandomName) and returns with `ret 30h`. Every place that shows the worker -- the label over them,
the selected-person panel (CVillagerManager::CheckForTempWorkerClick), an event or email naming them -- reads the
villager's name field, so the whole name shows wherever the name does.

THE HOOK.  The DLL retargets that one Init call: its handler calls Init (or another companion's handler there) and
then gives the Maid or the Gardener their last name. A worker's last name is drawn once per family slot (from the
pool, one the family has not used while any is left, as the Virtual Villagers patcher's unique last names) and kept in
the slot's Last Names record as a `staff<TAB>maid|gardener<TAB><last name>` line, so it is the same on every visit and
after every save and load, and the save stays stock. The first time each one gets it, the Family History log gets a
"Staff last name" record. A first name too long for the last name to fit keeps the first name alone that visit.

THE PIN.  SpawnTempWorkersDoing whole (F8h bytes), byte for byte the desktop object VillagerManager.obj's function:
its only relocations are its seven call rel32s (wildcards here), and the function holds no absolute address, so the
same bytes are in every executable variant wherever it is linked. The DLL finds it exactly once in the executable
sections; Init's call must be a call (E8) to a function that starts with Init's own first instructions, or to another
companion's handler outside the executable. Without the function, the DLL gives the family its last names as before
and the workers none.

VA is the B212 core executable's ("outputs\\VF2-B212-matrix-core\\Virtual Families 2 - B212.exe"), for reference only:
the DLL never uses an address.
"""
from __future__ import annotations

FUNCTION = "?SpawnTempWorkersDoing@CVillagerManager@@QAEXW4EBehavior@@@Z"
OBJ_FILE = "VillagerManager.obj"
B212_VA = 0x4CFA10
B212_UPDATE_VA = 0x4D08B0   # the same in B212's in-place update (MSVC 14.52; the first build's MSVC 14.51)
PIN_HEX = (
    "558BEC83EC0C8B4508894DF45356BE1E000000578D5EE73D9101000075058D731EEB0C3D92010000750ABE24000000BB01"
    "00000069C60CCC010003C16A006A648945F8C680F4870300008DB870CC0100E89B5DFAFF83C40405F6050000506A64E88B"
    "5DFAFF83C40405A0050000506A006A006A006A006A006A0068C8000000E86C5DFAFF83C404057C0100008BCF5033C083FE"
    "230F94C0506AFFE8E14BFFFFB81900000083FE2375058D46F5EB0B83FE24B9240000000F44C18B4DF86A01578981F43602"
    "008BCFE8640700008D45FF8BCF50FF7508E8A69CFFFF578BCFE88E3900008B4DF44683EB010F8545FFFFFF5F5E5B8BE55D"
    "C20400"
)
PIN = bytes.fromhex(PIN_HEX)
CALLS = (0x50, 0x60, 0x7F, 0x9A, 0xC7, 0xD5, 0xDD)     # the E8 of each call; its rel32 is a wildcard
WILD = tuple(off + 1 + k for off in CALLS for k in range(4))
CALL_INIT = 0x9A                                        # CVillager::Init(..12 args..), ecx = edi, esi = the slot
INIT_HEAD = bytes.fromhex("558BEC83EC145356578BF9E8")    # CVillager::Init's first instructions, to its first call
MAID_BEHAVIOR, GARDENER_BEHAVIOR = 0x191, 0x192
MAID_SLOT, GARDENER_SLOT = 0x23, 0x24
INIT_ARGS = 12                                          # Init's stack arguments (ret 30h)
ROLES = {MAID_SLOT: "maid", GARDENER_SLOT: "gardener"}
ROLE_TITLES = {"maid": "Maid", "gardener": "Gardener"}
RECORD_KIND = "staff"                                   # the Last Names record's line: staff<TAB>role<TAB>last name
HISTORY_RECORD = "Staff last name"
HISTORY_EXPORT = "B200History_StaffLastName"
HEADER = "b200lastnames_staff.h"


def mask() -> bytes:
    return bytes(1 if i in WILD else 0 for i in range(len(PIN)))


def find_all(data: bytes) -> list[int]:
    """Every place the pin is in `data` (the wildcards match anything)."""
    m = mask()
    first = PIN[:CALLS[0] + 1]
    out, at = [], data.find(first)
    while at >= 0:
        if at + len(PIN) <= len(data) and all(m[i] or data[at + i] == PIN[i] for i in range(len(PIN))):
            out.append(at)
        at = data.find(first, at + 1)
    return out


def render_header() -> str:
    def arr(b: bytes) -> str:
        return ", ".join(f"0x{x:02X}" for x in b)

    lines = [
        "// Generated from runtime/b200_staff_sites.py (render_header): the Maid and Gardener last names site.",
        "// Do not edit; tests/test_b200_staff_last_names.py checks it is a fresh render.",
        "#pragma once",
        f"static const unsigned char kStaffPin[{len(PIN)}] = {{ {arr(PIN)} }};",
        f"static const unsigned char kStaffMask[{len(PIN)}] = {{ {arr(mask())} }};",
        f"static const unsigned char kStaffInitHead[{len(INIT_HEAD)}] = {{ {arr(INIT_HEAD)} }};",
        f"#define LN_STAFF_PIN_LEN {len(PIN)}u",
        f"#define LN_STAFF_CALL_INIT 0x{CALL_INIT:X}u",
        f"#define LN_STAFF_INIT_HEAD_LEN {len(INIT_HEAD)}u",
        f"#define LN_STAFF_MAID_SLOT 0x{MAID_SLOT:X}",
        f"#define LN_STAFF_GARDENER_SLOT 0x{GARDENER_SLOT:X}",
        "",
    ]
    return "\n".join(lines)
