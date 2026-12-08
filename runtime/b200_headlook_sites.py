"""Head Look: every site in the B200 Virtual Families 2 executable that vf2headlook_b200.dll splices.

The owner wants VF2's Change Appearance to match the Virtual Villagers patcher and Virtual Families 1 (#183,
native/vf1headlook): each family member's head look is Auto (the game's own rule: the old head from 45 years, 900 age
units), Young (always the young head) or Old (always the old head), kept per person in the Head Look file beside the
save. The head value, the age and the save are never written.

The game picks the young or the old head with one inline test in each of its three person draws (the object files'
own code, which keep their symbols):

* CVillagerManager::DrawVillager (the house and the menu's family): `cmp [esi+ebx+236C4h], 384h` (11 bytes; the
  villager is esi + ebx + 1CC70h), then `cmovge eax, edx`. This test sits 1Ch bytes after the sex compare that Change
  Sex and Gender Presentation splices (runtime/b200_looks_sites.py dv_sex +0Fh, 7 bytes). The two splices never
  overlap: this pin starts after the sex compare's setne, and the shared dv_sex pin marks this test as a wildcard
  (DV_OLD_HEAD_TEST), so either DLL finds its pins whichever starts first, and each checks its own splice still holds
  the stock instruction before it writes.
* CVillager::DrawDetailVillager (Details, Adoption, the marriage proposal): `cmp [esi+6A54h], 384h` (10 bytes; the
  villager is esi), then `jl`.
* CVillager::DrawEventVillager (an event pop-up's portrait and the main screen's): `cmp [ebx+6A54h], 384h` (10 bytes;
  the villager is ebx), then `cmovge ecx, edx`. Change Sex's event_sex splice ends 9 bytes before this pin.

Skin Tones (vf2skin_b200.dll) pins these three functions whole, but the executable's loader starts it before the
companion that starts this DLL (vf2upgrades_b200.dll, from vf2outfits_b200.dll), so it has resolved before anything
here is written; Skin Tones writes only the functions' entries.

Each splice replaces the compare with a jmp to the DLL's stub: every register (and xmm0-xmm7) kept, the DRAWN age asked
for (the age under Auto, 0 under Young, 900 under Old), the same compare made against it, then back to the next
instruction with the flags as the stock compare leaves them. Everything else reads the real age.

Like every B200 companion the DLL holds NO game address. runtime/tools/gen_b200_headlook_sites.py renders the C header
and, given executables, proves every pin is found exactly once.
"""
from __future__ import annotations

DLL_NAME = "vf2headlook_b200.dll"
HOST_DLL = "vf2upgrades_b200.dll"        # starts this DLL while Details Screen Upgrades is on
STARTUP = "B200HeadLook_Startup"
STATUS_EXPORT = "B200HeadLook_Status"
STATUS_MAGIC = 0x4C483242                # 'B2HL'
OLD_HEAD_UNITS = 0x384                   # 900 age units = 45 years
STORE_KIND = "Head Look"
STORE_MAGIC = "VFP HEAD LOOK 1"
DV_VILLAGER_DISP = 0x236C4 - 0x6A54      # DrawVillager's villager: esi + ebx + this


class Pin:
    """One exact run of the executable. `wild`: offsets of 4-byte wildcards (call displacements). `splice`: (offset,
    length) of the compare the DLL replaces. `reg`: the register that holds the villager (or esi+ebx for DrawVillager)."""

    def __init__(self, name: str, hexbytes: str, wild: tuple[int, ...], splice: tuple[int, int], compare: str,
                 reg: str, note: str):
        self.name = name
        self.bytes = bytes.fromhex(hexbytes)
        self.wild = wild
        self.splice = splice
        self.compare = bytes.fromhex(compare)
        self.reg = reg
        self.note = note

    def mask(self) -> bytes:
        m = bytearray(len(self.bytes))
        for off in self.wild:
            for k in range(4):
                m[off + k] = 1
        return bytes(m)


DV_AGE = Pin(
    "dv_age",
    "8945E48B841EF43602008945E833C081BC1EC4360200840300000F4DC28945B483F907770D8B841E008803008D0CC1894DE0",
    (), (0x0F, 11), "81BC1EC436020084030000", "esi+ebx",
    "CVillagerManager::DrawVillager: the old-head test (+0Fh, 11 bytes: cmp [esi+ebx+236C4h], 384h) before cmovge "
    "eax, edx; starts after the sex compare's setne (Change Sex's splice).",
)
DETAIL_AGE = Pin(
    "detail_age",
    "8B4DF88B75D82B0803CF8B7DE02B780403FB894DF881BE546A0000840300007C118B4DF4E800000000992BC28BC8D1F9EB0233C9",
    (0x25,), (0x15, 10), "81BE546A000084030000", "esi",
    "CVillager::DrawDetailVillager: the old-head test (+15h, 10 bytes: cmp [esi+6A54h], 384h) before jl; "
    "ldwImageGrid::GetColumnCount at +24h.",
)
EVENT_AGE = Pin(
    "event_age",
    "C745F80000000033C98945F481BB546A000084030000C745EC000000000F4DCA894DD8F30F2CC8F30F1045FC894DDC",
    (), (0x0C, 10), "81BB546A000084030000", "ebx",
    "CVillager::DrawEventVillager: the old-head test (+0Ch, 10 bytes: cmp [ebx+6A54h], 384h) before cmovge ecx, "
    "edx; starts after the sex compare's setne (Change Sex's splice).",
)

PINS = (DV_AGE, DETAIL_AGE, EVENT_AGE)
