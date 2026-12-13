"""Skin Tones for random new people: the one game site vf2skin_b200.dll hooks for them.

The owner (2026-12-07/08): "when rolling random villagers, skin tones should be randomly picked too", "same for: random
adoptions (all ways, events, buying it in the cheat menu etc!!!!)", "and marriage propsals too!!!!!!!!!!".

THE GAME.  Every brand-new random person Virtual Families 2 makes is made by ONE function, the three-argument
CVillagerManager::SpawnSpecificPeep(int, EGender, int) (VillagerManager.obj): it pushes nine zeros (no names, no
parents' looks, no place) and calls the twelve-argument SpawnSpecificPeep, which takes an empty household slot
(FindEmptySlot) and runs CVillager::Init on it (a random first name, head, body, likes...); it returns the slot. Its
callers, the same six in every one of the 32 B212 matrix executables (tests/test_b200_skin_random_people.py checks
each executable):

* CAdoptionScene::GeneratePeepCandidate -- the Adoption Certificate's candidate (a new family's founder); Try Again
  calls it again (and deactivates the candidate before);
* CDatingScene::GeneratePeepCandidate -- the marriage proposal's suitor; Reject (B156) calls it again;
* The Little Visitor 1 and 2 (CIslandEvents) -- the adoption events;
* CScrollingStoreScene::HandleUpgrade's Adoption Services -- the store's adoption (the cheat menu, Special Upgrades
  and Upgrade Me! buy it through the same store purchase);
* Revive (the generated VF2ReviveBringBack) -- it then gives the revived person their kept tone (B200Skin_ToneGive).

A birth is never made here: CVillager::Impregnate calls the twelve-argument function itself and twins and triplets
are copies (SpawnSpecificPeep(CVillager &) -> CVillager::InitTwin). The visiting Maid, Gardener and other temporary
workers are made by CVillagerManager::SpawnTempWorkersDoing in slots 1Eh..24h, outside the household; the DLL hooks
their CVillager::Init call separately (the Last Names visiting-workers pin, b200_staff_sites) and counts each visit;
each worker's random tone is rolled from the visit's own record (slot, sex, whole name), so it survives a save and load.

THE HOOK.  The DLL retargets the wrapper's one call (+1Eh): its handler makes the same call (the stock function, or
another companion's handler outside the executable) and then gives the new person in the returned slot a tone by the
random rule (RandomTone: the Preferred skin tone 4 in 5, else any of the eleven), at once, so the certificate or the
proposal shows it straight away and every re-roll rolls again. The adoption and dating candidates stay inactive until
accepted, and Accept types a name in (the Last Names DLL may add a last name, Allow Same-Sex Marriage flips the
suitor's sex): the person keeps the tone through that (the slot, head and body are theirs).

THE PIN.  The wrapper whole (27h bytes), byte for byte VillagerManager.obj's function: its only relocation is the
call's rel32 (a wildcard here), and it holds no absolute address, so the same bytes are in every executable variant
wherever it is linked. The DLL finds it exactly once in the executable sections; the call must be a call (E8) to a
function that starts as the twelve-argument SpawnSpecificPeep does (TARGET_HEAD), or to another companion's handler
outside the executable. Without the site, Skin Tones installs as before and gives a new person a random tone the
first time it is drawn while in the house.

VA is the B212 core executable's ("outputs\\VF2-B212-matrix-core\\Virtual Families 2 - B212.exe"), for reference only:
the DLL never uses an address.
"""
from __future__ import annotations

FUNCTION = "?SpawnSpecificPeep@CVillagerManager@@QAE?BHHW4EGender@@H@Z"
TARGET_FUNCTION = "?SpawnSpecificPeep@CVillagerManager@@QAE?BHHW4EGender@@HPBD1HHHHHH_N@Z"
OBJ_FILE = "VillagerManager.obj"
B212_VA = 0x4CF980
PIN_HEX = "558BEC6A006A006A006A006A006A006A006A006A00FF7510FF750CFF7508E8000000005DC20C00"
PIN = bytes.fromhex(PIN_HEX)
CALL = 0x1E                                             # the E8 of the one call; its rel32 is a wildcard
WILD = tuple(CALL + 1 + k for k in range(4))
TARGET_HEAD = bytes.fromhex("558BEC56578BF9E8")         # the twelve-argument function, to its FindEmptySlot call
TARGET_ARGS = 12                                        # its stack arguments (ret 30h)
# The callers in the B212 core executable (reference only): what each one is.
B212_CALLERS = {
    0x4036C8: "CAdoptionScene::GeneratePeepCandidate (Adoption Certificate; Try Again)",
    0x452E46: "CDatingScene::GeneratePeepCandidate (marriage proposal; Reject)",
    0x471964: "The Little Visitor 1 (CIslandEvents)",
    0x4719B4: "The Little Visitor 2 (CIslandEvents)",
    0x48C9A5: "CScrollingStoreScene::HandleUpgrade: Adoption Services",
    0x4BCD8B: "Revive (VF2ReviveBringBack)",
}
# The same in B212's in-place update, whose executables MSVC 14.52 builds (the first build's MSVC 14.51): the game's
# own five callers stay where they were, the wrapper and Revive's generated caller move (reference only too).
B212_UPDATE_VA = 0x4D0820
B212_UPDATE_CALLERS = {**{va: what for va, what in B212_CALLERS.items() if va != 0x4BCD8B},
                       0x4BDE1A: "Revive (VF2ReviveBringBack)"}
# B212's second in-place update (#667's purchase logging grows the generated code, so the wrapper and Revive's caller
# move again; the game's own five callers stay). Reference only.
B212_UPDATE2_VA = 0x4D14C0
B212_UPDATE2_CALLERS = {**{va: what for va, what in B212_CALLERS.items() if va != 0x4BCD8B},
                        0x4BE78A: "Revive (VF2ReviveBringBack)"}
# The B212 matrix built from main d7c1002a with Pick an Event's scroll bars (#680's Pick and the scroll bar port grow the
# generated code, so the wrapper and Revive's caller move again; the game's own five callers stay). Reference only.
B212_UPDATE3_VA = 0x4D4130
B212_UPDATE3_CALLERS = {**{va: what for va, what in B212_CALLERS.items() if va != 0x4BCD8B},
                        0x4BFA9A: "Revive (VF2ReviveBringBack)"}
HEADER = "b200skin_spawn.h"


def mask() -> bytes:
    return bytes(1 if i in WILD else 0 for i in range(len(PIN)))


def find_all(data: bytes) -> list[int]:
    """Every place the pin is in `data` (the wildcards match anything)."""
    m = mask()
    first = PIN[:CALL + 1]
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
        "// Generated from runtime/b200_skin_spawn_sites.py (render_header): the random new people's site.",
        "// Do not edit; tests/test_b200_skin_random_people.py checks it is a fresh render.",
        "#pragma once",
        f"static const unsigned char kSpawnPin[{len(PIN)}] = {{ {arr(PIN)} }};",
        f"static const unsigned char kSpawnMask[{len(PIN)}] = {{ {arr(mask())} }};",
        f"static const unsigned char kSpawnTargetHead[{len(TARGET_HEAD)}] = {{ {arr(TARGET_HEAD)} }};",
        f"#define SKIN_SPAWN_PIN_LEN {len(PIN)}u",
        f"#define SKIN_SPAWN_CALL 0x{CALL:X}u",
        f"#define SKIN_SPAWN_TARGET_HEAD_LEN {len(TARGET_HEAD)}u",
        "",
    ]
    return "\n".join(lines)
