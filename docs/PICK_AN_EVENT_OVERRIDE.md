# Pick an Event: the needs table and the override

The area 1 spec (2026-12-11) asks Pick an Event to match the Virtual Villagers patcher's Pick Island Event: every
event that can't happen right now says why, and an Override box lets the player pick most of those anyway. This page
is the evidence behind `PICK_NEEDS_SENTENCES` and `PICK_FORCE_ROWS` in `work/patch_mobile_furniture_pack.py`
(the generated `kVF2PickForceRows`), and what the override does in the game.

## Where the answers come from

Every event's row was traced in the B200 desktop objects (`IslandEvents.obj`, the game's own compiled code): its
`CanFire` (vtable +04h), `CalcAward`, `GetResultDescription` and `ImpactGame`. The tests read the same objects
(`tests/test_b200_pick_event.py`, set `VF2_DESKTOP_OBJ_DIR`):

- `test_the_needs_table_is_the_games_own_code`: `CIslandEvents`' constructor fills `mEventList[1..0x60]` (the class of
  each index below); events 64..96 are `CIslandEventChoiceAB`; every event the override may force has the 17-entry
  table the picker copies; a forced event that fills its own family member picks that kind the event's own way
  (`GetRandomVillager` with the same selector its `CanFire` uses); a forced choice event always has its family member;
  and a forced event's own code only calls money (`CMoney::Adjust`), moods, plans, careers, symptoms, weather, weeds,
  food and sound routines: nothing that adds or removes a person, an item or a record.
- `CMoney::Adjust` never leaves the family below $0 (a negative amount larger than the balance sets it to 0), so a
  forced fee with too little money takes what there is.
- `test_the_test_call_shows_nothing`: the picker marks each row with the private `CIslandEvents::FireEvent(scene,
  email, test = true)`. In the game's code the test branch (`cmp byte [ebp+10h], 0` / `mov al, 1`) comes after only
  the `CanFire` and e-mail flag calls, and before `GetRandom`, the event dialog, `DoModal` and `mEventHasFired`. The
  C++ harness (`test_the_purchase_runs`) runs the purchase, the dialog and the override with stand-in events.

## What the override does

With the box ticked (it asks first, with Cancel as the default, and is unticked every time the window opens), a row
marked " (only with the override)" can be picked. When it plays, the picker gives the chosen event a copy of its own
17-entry table with only `CanFire` changed: the stand-in fills the family member the event needs (picked the game's
own way, as `CanFire` would) and answers yes. The event's own `CalcAward`, `GetResultDescription` and `ImpactGame`
run unchanged; the event's table pointer is put back right after the call. Nothing else in the game is written.

Events that stay closed even with the override:

- an event whose only need is a kind of family member (the override has nobody to give it);
- an event that needs two different children (75 CEventAdultProof: its own code picks one child and counts at least
  two);
- an event that writes a record with no room for it (64 and 65 CEventTheLittleVisitor1/2: a new child; 69, 76, 77
  and 78: the tool tray);
- an event whose own code goes wrong without its condition (39 CEventTheLandscapeAward's award goes below zero with
  many weeds; 57 CEventTVNight sends everyone to a TV that is not there; 58 CEventBBQParty needs the grill it walks to);
- an event that never happens in the original game and was not traced as safe (29 CEventTheNeighborHammock, 95
  CEventTheRareBird), and two choice events whose own code could not be shown safe (66 CEventEPAVisit, 88
  CEventTheCollector): they say "it can not be forced safely" (the Virtual Villagers patcher's own words).

52 CEventTheEarthquake also never happens in the original game (its `CanFire` is always false), but its `ImpactGame`
does nothing, so it may be forced: the player sees its popup and nothing changes.

60 CEventThePhotoContest needs two or more family members only in its `CanFire` (`Population() > 1`); its `CalcAward`
rolls the prize and its `ImpactGame` only changes the money, and no family member is used, so it may be forced with
one family member, as the Virtual Families 1 patcher forces it.

The events after the game's own (More Events) answer for themselves: the Custom Events DLL's
`B200CustomEvents_MoreCanOverride` and `B200CustomEvents_MorePlayIndexOverride` skip only the night and weather tests.

A pick bought with the override is kept in Pending Events.dat with 0x100 added to its source. An executable from
before B213 does not know that bit: it reads the pick as neither a game event nor an added one, so it does not find
it among the custom events and gives the money back. Its record is still labeled `Pick an Event` (that executable
labels everything but a custom event so), with the reason "It could not happen when it was due.", but without the
event's title. Nothing is played forced and nothing is lost: the price comes back. A pick bought without the
override is read the same way by both executables.

## The table

"plain" is a `CIslandEvent`, "choice" a `CIslandEventChoiceAB`. "always possible": its `CanFire` always says yes.

| Index | Class | Kind | Not possible right now when | With the override |
|---|---|---|---|---|
| 1 | CEventTheSecretAdmirer | plain | it needs the family to have only one member | forced (its family member: a worker, picked the game's way) |
| 2 | CEventIAteSoup | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 3 | CEventIAmOnABoat | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 4 | CEventSoManyBabies | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 5 | CEventOhSoClever | plain | it needs $750 or more | forced (its family member: a worker, picked the game's way) |
| 6 | CEventStatusSingle | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 7 | CEventILostMyPants | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 8 | CEventBoring | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 9 | CEventLikes | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 10 | CEventTheElectricBillError | plain | always possible | - |
| 11 | CEventTheElectricBillGift | plain | always possible | - |
| 12 | CEventTheSpam1 | plain | it needs a family without the Anti-Spam Software | forced (its family member: a worker, picked the game's way) |
| 13 | CEventTheProfessionalFee | plain | it needs $750 or more | forced (its family member: a worker, picked the game's way) |
| 14 | CEventTheProfessionalBonus | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 15 | CEventTheProfessionalNetwork | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 16 | CEventTheProfessionalAward | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 17 | CEventTheInfringementComplaint | plain | it needs $750 or more, and then it happens half the time | forced (its family member: a worker, picked the game's way) |
| 18 | CEventTheTaxAuditFee | plain | it needs $750 or more, and then it happens half the time | forced (its family member: a worker, picked the game's way) |
| 19 | CEventTheTaxAuditGift | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 20 | CEventTheSpamBiggerBrain | plain | it needs a family without the Anti-Spam Software | forced |
| 21 | CEventTheSpamNigerianLottery | plain | it needs a family without the Anti-Spam Software | forced |
| 22 | CEventTheSpamCarInsurance | plain | it needs a family without the Anti-Spam Software | forced |
| 23 | CEventTheSpamWhatsWhat | plain | it needs a family without the Anti-Spam Software | forced |
| 24 | CEventTheOldFriendGood | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 25 | CEventTheOldFriendBad | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 26 | CEventTheOldFriendAngry | plain | it needs a family member 14 or older who has a job, lives at home and is not pregnant | stays closed: it needs a family member 14 or older who has a job, lives at home and is not pregnant |
| 27 | CEventTheNeighborCollectible | plain | always possible | - |
| 28 | CEventTheNeighborWeather | plain | it needs sunny or cloudy weather | forced |
| 29 | CEventTheNeighborHammock | plain | it never happens in the original game | stays closed: it can not be forced safely |
| 30 | CEventTheGreatAuntPresent | plain | always possible | - |
| 31 | CEventThePreferredCustomer | plain | always possible | - |
| 32 | CEventTheCraftFair | plain | always possible | - |
| 33 | CEventTheRebateDeny | plain | it needs a flat-screen TV in the house | forced |
| 34 | CEventTheRebateAccept | plain | it needs a flat-screen TV in the house | forced |
| 35 | CEventTheHelpfulChild | plain | always possible | - |
| 36 | CEventTheBadCookies | plain | always possible | - |
| 37 | CEventTheOfficeCollectionMower | plain | it needs $750 or more | forced (its family member: a worker, picked the game's way) |
| 38 | CEventTheOfficeCollectionBaby | plain | always possible | - |
| 39 | CEventTheLandscapeAward | plain | it needs 5 weeds or fewer in the yard | stays closed: it needs 5 weeds or fewer in the yard |
| 40 | CEventTheKiteContest | plain | always possible | - |
| 41 | CEventTheOverdueBook | plain | it needs $750 or more | forced (its family member: a worker, picked the game's way) |
| 42 | CEventTheHotDogEatingContest | plain | always possible | - |
| 43 | CEventTheBakeSale | plain | always possible | - |
| 44 | CEventTheNCA | plain | it needs a child at home and $750 or more | forced |
| 45 | CEventTheAngryNote | plain | always possible | - |
| 46 | CEventTheSadNote | plain | always possible | - |
| 47 | CEventTheRoomSpecification | plain | always possible | - |
| 48 | CEventTheRSVP | plain | always possible | - |
| 49 | CEventTheFuneralBook | plain | always possible | - |
| 50 | CEventTheAdoptionResponse | plain | always possible | - |
| 51 | CEventTheDeed | plain | always possible | - |
| 52 | CEventTheEarthquake | plain | it never happens in the original game | forced |
| 53 | CEventTheNAS | plain | it needs weeds in the yard and $750 or more | forced |
| 54 | CEventTheBirdwatcherSociety | plain | always possible | - |
| 55 | CEventAllergySeason | plain | always possible | - |
| 56 | CEventAdoptionDay | plain | always possible | - |
| 57 | CEventTVNight | plain | it needs a TV | stays closed: it needs a TV |
| 58 | CEventBBQParty | plain | it needs a barbecue grill | stays closed: it needs a barbecue grill |
| 59 | CEventTheBrokenWindow | plain | always possible | - |
| 60 | CEventThePhotoContest | plain | it needs two or more family members | forced |
| 61 | CEventTheCommunityAssociation | plain | it needs $750 or more | forced |
| 62 | CEventTheBlowingTrash | plain | always possible | - |
| 63 | CEventTheLawnService | plain | always possible | - |
| 64 | CEventTheLittleVisitor1 | choice | it needs room for another child | stays closed: it needs room for another child |
| 65 | CEventTheLittleVisitor2 | choice | it needs room for another child | stays closed: it needs room for another child |
| 66 | CEventEPAVisit | choice | it needs what the event's own code checks for | stays closed: it can not be forced safely |
| 67 | CEventChemicalManifest | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 68 | CEventBoySellingCupcakes | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 69 | CEventGirlSellingMagazines | choice | it needs a free spot in the tool tray | stays closed: it needs a free spot in the tool tray |
| 70 | CEventRanOutOfDiapers | choice | it needs a working adult or an elder at home, and a baby | stays closed: it needs a working adult or an elder at home, and a baby |
| 71 | CEventTheBugWhisperer | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 72 | CEventDiaperRash | choice | it needs a working adult or an elder at home, and a baby | stays closed: it needs a working adult or an elder at home, and a baby |
| 73 | CEventBinky | choice | it needs a working adult or an elder at home, and a baby | stays closed: it needs a working adult or an elder at home, and a baby |
| 74 | CEventCollectingContest | choice | it needs a working adult or an elder at home | stays closed: it needs a working adult or an elder at home |
| 75 | CEventAdultProof | choice | it needs at least two children at home | stays closed: it needs at least two children at home |
| 76 | CEventASmallPackage | choice | it needs a free spot in the tool tray | stays closed: it needs a free spot in the tool tray |
| 77 | CEventAMediumBrownBox | choice | it needs a free spot in the tool tray | stays closed: it needs a free spot in the tool tray |
| 78 | CEventACealedGreenBag | choice | it needs a free spot in the tool tray | stays closed: it needs a free spot in the tool tray |
| 79 | CEventATinyWhiteBox | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 80 | CEventASratchOffLotteryTicket | choice | it needs more than $21 | forced (only once its own code picked its family member) |
| 81 | CEventTheWrongAddress | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 82 | CEventTheDeliveryTruck | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 83 | CEventTheTalentScout | choice | it needs a child at home | stays closed: it needs a child at home |
| 84 | CEventTheBeautyContest | choice | it needs a child at home | stays closed: it needs a child at home |
| 85 | CEventLandscapingServices | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 86 | CEventHouseKeepingServices | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 87 | CEventTotalHouseCarePackageServices | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 88 | CEventTheCollector | choice | it needs what the event's own code checks for | stays closed: it can not be forced safely |
| 89 | CEventTheWaterPressureSurge | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 90 | CEventProfessionalCareerTraining | choice | it needs a mom or dad at home and more than $255 | forced (only once its own code picked its family member) |
| 91 | CEventTheTrainer | choice | it needs a mom or dad at home and more than $5 | forced (only once its own code picked its family member) |
| 92 | CEventTheCookingClass | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 93 | CEventThePowerFailure | choice | it needs a family member at home | stays closed: it needs a family member at home |
| 94 | CEventCareerChangeCouncelor | choice | it needs a working mom or dad at home | stays closed: it needs a working mom or dad at home |
| 95 | CEventTheRareBird | choice | it never happens in the original game | stays closed: it can not be forced safely |
| 96 | CEventTheSchoolFundraiser | choice | it needs a working mom or dad at home | stays closed: it needs a working mom or dad at home |
