"""Random Events Scale With Money: every site in the B200 Virtual Families 2 executable that vf2moneyevents_b200.dll
reads or retargets.

PROVEN. The pins were written from the disassembly of the desktop IslandEvents.obj (work/IslandEvents_dump.txt,
dumpbin /disasm with its relocations) and proved on 2026-12-15: runtime/tools/gen_b200_money_events_sites.py --exe
exited 0 on the B200 and B209 core executables and on the B213 core. Every pin was found exactly once in each, and every derivation agreed (one CMoney, one mEventList, one UpdateInterest, The
Broken Window's money call the same as The Talent Scout's, one compose routine). The capstone disassembly at each
address matched the pin's meaning, and the four that overlap Family History's proven pins (ie_dialog_ctor,
ied_handle_message, ie_scan, ev_talent_scout in runtime/b200_history_sites.py) resolve to the same addresses. Where
the B200 and B209 core executables put them (the same in both; `va` below):

    ied_open_compose 0x46CA47   ied_click_compose 0x470A88   ie_event_list 0x46F371
    ev_bill_money    0x46E440   ev_scout_pay      0x471F40   ev_window_pay 0x4713E0

The B213 core resolves too, each 40h or 50h later (the same shift as Family History's B213 pins): 0x46CA97,
0x470AC8, 0x46F3B1, 0x46E480, 0x471F80, 0x471420.

The owner's decision Q55 ("Scale by money only", 2026-12-15) is the Virtual Families 1 patcher's
EventsScaleWithMoney (native/vf1fun/money_events.inc), itself the Virtual Villagers Fun Patcher's "Island Events
Scale With Stored Food and Tech Points" with the family's MONEY as the stored amount:

THE RULE. A Random Event's money gain or loss becomes the game's own amount plus a tenth of the family's money at that
moment (whole dollars, rounded down; none when the money is $0 or less), never less than the game's own amount, with
its own sign; $0 stays $0; the sum is kept within a 32-bit int. The money is the CMoney balance (a double at CMoney+0),
read after CMoney::UpdateInterest, as the game reads it.

WHICH AMOUNTS (the events found by their description string id, vtable +0Ch, and only when the event object is one of
the game's own: an entry of CIslandEvents::mEventList, so a Custom Event or More Event is never touched):
* OPEN: the event's award (+0Ch), right after the dialog's CalcAward (vtable +3Ch) and before its words are composed
  (ComposeStringFromTemplate prints the award as {award}), so the popup shows the scaled amount and ImpactGame gives
  or takes exactly that. The 24 e-mails and popups whose words show the award, The Talent Scout's advance and The
  Mysterious Collector's offer.
* CLICK: choice A (dialog +830h = 0) clicked, after the event's result text (vtable +2Ch) set the award and before
  the result words are composed: The Talent Scout (set again there), the Scratch-Off Lottery Ticket's prize ($0 when
  the ticket loses stays $0) and The Rare Bird's bill (set by its choice, vtable +38h). CLICK_B: choice B (+830h = 1)
  the same way: The Delivery Truck's delivery fee from the neighbor (set by its choice, vtable +38h).
* The Electric Bill Error keeps the game's own rule: never more than the money there is (CLAMP).
* The Broken Window: rand(30) + 1 dollars rolled inside its ImpactGame and never shown, at its own money call.
NOT SCALED: a price the event's words name as a number before the player chooses (the 20-coin lottery ticket, the
10-coin contest entries and the contests' named prizes, the cleaning and landscaping services, the career training
and the trainer, the sellers and the fundraiser at the door): the text cannot show another amount. The career pay that
Professional Network, Professional Association Award and Professional Career Training bring is salary (the 0.1-10x
Salary Payouts slider's), never an event's award.

Like every B200 companion the DLL holds NO game address: it finds each run, reads the globals out of the live code,
and retargets three calls (all or none), each still calling what the run's other evidence says it calls: the dialog
constructor's body compose call, HandleMessage's result compose call, and The Broken Window's money call. The money
routine itself is never changed. Nothing is saved: the patch can be ticked or unticked at any time.
"""
from __future__ import annotations

import re

PROVEN = True                            # proved on the B200 and B209 core executables (and B213), 2026-12-15
DLL_NAME = "vf2moneyevents_b200.dll"
HOST_DLL = "vf2history_b200.dll"         # loads this DLL while vf2moneyevents.ini says EventsScaleWithMoney=1
INI_NAME = "vf2moneyevents.ini"
INI_SECTION = "Patches"
INI_KEY = "EventsScaleWithMoney"
STARTUP_EXPORT = "B200MoneyEvents_Startup"
SCALE_EXPORT = "B200MoneyEvents_Scale"   # More Events' money (vf2customevents_b200.dll asks it)
STATUS_EXPORT = "B200MoneyEvents_Status"
STATUS_MAGIC = 0x4D453242                # 'B2EM'

# Layout constants, each an operand of a pinned run below (check() proves they are).
DIALOG_EVENT = 0x50                      # CIslandEventDialog+50h: the CIslandEvent it shows
DIALOG_CHOICE = 0x830                    # CIslandEventDialog+830h: the choice clicked, 0 A, 1 B
EVENT_AWARD = 0x0C                       # CIslandEvent+0Ch: the award {award} prints (GetAwardAmount, vtable +40h)
EVENT_DESCRIPTION_VSLOT = 0x0C           # vtable +0Ch: the description's string id (thiscall, no argument)
EVENT_CALC_AWARD_VSLOT = 0x3C            # vtable +3Ch: CalcAward(), called by the dialog constructor
EVENT_RESULT_VSLOT = 0x2C                # vtable +2Ch: GetResultDescription(int choice)
EVENT_LIST_MAX = 0x7F                    # the scan's count is an imm8 (0x61 in the desktop object)

OPEN, CLICK, CLAMP, CLICK_B = 1, 2, 4, 8

# (description string id, the event, when its award is scaled). The ids are the events' GetDescription constants
# (work/IslandEvents_dump.txt); for every OPEN event the description is the text that prints {award}.
EVENTS = (
    (2197, "The Electric Bill Error", OPEN | CLAMP),
    (2199, "The Electric Bill Gift", OPEN),
    (2203, "The Professional Association Fee", OPEN),
    (2205, "The Professional Bonus", OPEN),
    (2213, "The Tax Audit fee", OPEN),
    (2215, "The Tax Audit gift", OPEN),
    (2237, "The Great Aunt's Present", OPEN),
    (2239, "The Preferred Customer", OPEN),
    (2241, "The Craft Fair", OPEN),
    (2245, "The Rebate", OPEN),
    (2247, "The Helpful Child", OPEN),
    (2249, "The Bad Cookies", OPEN),
    (2251, "The Office Collection (mower)", OPEN),
    (2253, "The Office Collection (baby)", OPEN),
    (2255, "The Landscape Award", OPEN),
    (2257, "The Kite Contest", OPEN),
    (2259, "The Overdue Book", OPEN),
    (2261, "The Hot Dog Eating Contest", OPEN),
    (2263, "The Bake Sale", OPEN),
    (2265, "The Neighborhood Children's Association", OPEN),
    (2283, "The Neighborhood Aesthetic Society", OPEN),
    (2285, "The Birdwatcher Society", OPEN),
    (2297, "The Photo Contest", OPEN),
    (2299, "The Community Association", OPEN),
    (2409, "The Scratch-Off Lottery Ticket", CLICK),
    (2422, "The Delivery Truck", CLICK_B),
    (2428, "The Talent Scout", OPEN | CLICK),
    (2459, "The Mysterious Collector", OPEN),
    (2502, "The Rare Bird", CLICK),
)
BROKEN_WINDOW_DESCRIPTION = 2295         # its money is rolled in ImpactGame: ev_window_pay below


class Pin:
    """One run of the executable's code. `hexbytes`: the bytes, "??" for a wildcard byte (a relocated field or a call's
    displacement). `va`: where the B200 core executable has it (proved). `hook`: offset of
    the E8 call the DLL retargets. `fields`: {name: offset} of the 4-byte relocated fields the DLL reads. `calls`:
    {name: offset} of E8 calls whose targets the DLL compares. `count`: offset of the event count's imm8."""

    def __init__(self, name: str, hexbytes: str, va: int | None, note: str, hook: int | None = None,
                 fields: dict[str, tuple[int, ...]] | None = None, calls: dict[str, tuple[int, ...]] | None = None,
                 count: int | None = None):
        tokens = re.findall(r"\?\?|[0-9A-Fa-f]{2}", hexbytes)
        if "".join(tokens) != hexbytes.replace(" ", ""):
            raise ValueError(f"{name}: not hex")
        self.name = name
        self.bytes = bytes(0 if t == "??" else int(t, 16) for t in tokens)
        self.wild = tuple(i for i, t in enumerate(tokens) if t == "??")
        self.va = va
        self.note = note
        self.hook = hook
        self.fields = fields or {}
        self.calls = calls or {}
        self.count = count

    def mask(self) -> bytes:
        m = bytearray(len(self.bytes))
        for i in self.wild:
            m[i] = 1
        return bytes(m)


IED_OPEN_COMPOSE = Pin(
    "ied_open_compose",
    "8B4B508B01FF503C83BB380800000075348B4B508B01FF504085C079288D7358C606008B4B5068D00700008B01FF500C8B4DE450"
    "E8????????5056E8????????83C40CEB138B4B508B01FF500C508BCBE8????????",
    0x46CA47,   # ie_dialog_ctor (0x46C5D0, proved by Family History) + 477h
    "CIslandEventDialog::CIslandEventDialog(CIslandEvent *), +477h: CalcAward (vtable +3Ch); with no target villager "
    "and a negative award the plain description is copied, else ComposeStringFromTemplate(the description, vtable "
    "+0Ch) at +50h, which prints {award}. Retargeted at +50h: the award scaled, then the game's compose.",
    hook=0x50,
)
IED_CLICK_COMPOSE = Pin(
    "ied_click_compose",
    "8B4E5033D283FF020F95C28996300800008B0152FF50388B4E50FFB6300800008B01FF502C508BCEE8????????",
    0x470A88,   # ied_handle_message (0x470A10, proved by Family History) + 78h
    "CIslandEventDialog::HandleMessage(int, long), +78h: button 2 or 3 stores 0 or 1 in +830h, CalcAward(choice) "
    "(vtable +38h), GetResultDescription(choice) (vtable +2Ch), then ComposeStringFromTemplate at +28h. Retargeted at "
    "+28h: choice A's award scaled, then the game's compose.",
    hook=0x28,
)
IE_EVENT_LIST = Pin(
    "ie_event_list",
    "8B0CB5????????85C9742F8B018B4004FFD084C074248B0CB5????????8B018B4014FFD084DB750684C07406EB0C84C0740889B4BD"
    "6CFEFFFF474683FE??7CC0",
    0x46F371,   # Family History's ie_scan, the same first 3Ah bytes, then cmp esi, count / jl
    "CIslandEvents::FireEvent's candidate scan over mEventList (+3h and +19h, the same address) for esi below the "
    "count (imm8 at +3Dh; 61h in the desktop object). Read only: an event is the game's own when it is in this list.",
    fields={"event_list": (0x03, 0x19)},
    count=0x3D,
)
EV_BILL_MONEY = Pin(
    "ev_bill_money",
    "566A148BF1E8????????83C00583C40489460C85C07E36B9????????E8????????8B460C660F6EC0F30FE6C0660F2F05????????"
    "7615B9????????E8????????F20F2C05????????89460C85C07507C7460C000000005EC3",
    0x46E440,   # proved on the B200 and B209 core executables
    "CEventTheElectricBillError::CalcAward(): award = rand(20) + 5, then no more than the money "
    "(CMoney::UpdateInterest, then the balance at CMoney+0 compared and truncated). Read only: the CMoney global "
    "(+18h, +30h, +37h, +44h, all the same) and CMoney::UpdateInterest (the calls at +1Ch and +3Bh, the same target).",
    fields={"money": (0x18, 0x30, 0x37, 0x44)},
    calls={"update_interest": (0x1C, 0x3B)},
)
EV_SCOUT_PAY = Pin(
    "ev_scout_pay",
    "558BEC837D0800568BF1752D8B4E046A0051E8????????8B4E04E8????????660F6E460C0F5BC06A0151B9????????F30F110424"
    "E8????????5E5DC20400",
    0x471F40,   # Family History's ev_talent_scout, the same bytes
    "CEventTheTalentScout::ImpactGame(int): choice A pays the award through the game's money call (B200: the "
    "store's money wrapper) on the CMoney global (+2Bh). Read only: the money call (+34h) and the CMoney global, "
    "which The Broken Window's run must agree with.",
    fields={"money": (0x2B,)},
    calls={"money_call": (0x34,)},
)
EV_WINDOW_PAY = Pin(
    "ev_window_pay",
    "6A1EE8????????4083C404660F6EC00F5BC06A0151B9????????F30F110424E8????????C3",
    0x4713E0,   # proved on the B200 and B209 core executables
    "CEventTheBrokenWindow::ImpactGame(): the money call with rand(30) + 1 dollars (float, then bool 1) on the CMoney "
    "global (+16h). Retargeted at +1Fh: the amount scaled, then the call it made (the same as The Talent Scout's).",
    hook=0x1F,
    fields={"money": (0x16,)},
    calls={"money_call": (0x1F,)},
)

PINS = (IED_OPEN_COMPOSE, IED_CLICK_COMPOSE, IE_EVENT_LIST, EV_BILL_MONEY, EV_SCOUT_PAY, EV_WINDOW_PAY)
HOOKED = (IED_OPEN_COMPOSE, IED_CLICK_COMPOSE, EV_WINDOW_PAY)
