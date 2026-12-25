"""Picked events wait (the owner: "Popup events just appear once the cheat menu is closed"; "Email events appear as
actual emails that need a person dropped on the computer to see").

The generator's own C++ for the waiting picks (from "// ---- Picked events wait" to VF2EventsDeliverPending) is cut
out, compiled against stand-ins of the game and of the DLL (/W4 /WX) and run with the real file calls: Pending
Events.dat is written beside the test program. Checked: a pick is only kept in the store; a popup plays at the first
update after the store (only for its own save and family), an e-mail only when it is read at the computer; a pick
survives a restart; an event that is no longer the same refunds; a custom pick is found again by its fingerprint when
the player's folder changed (Codex on #611); a pick that can't be written to disk is refused (Codex on #611); a pick
is written off the file BEFORE it plays, and when that write fails it is not played but stays waiting and is tried
again later, so a paid pick never plays twice and is never lost (the coordinator, 12-05); a damaged file is ignored.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VCVARS = os.environ.get("VF2_VCVARS32")


def block() -> str:
    gen = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    start = gen.index("// ---- Picked events wait")
    head = 'extern "C" bool __fastcall VF2EventsDeliverPending(void *community, void *) {'
    end = gen.index("\n}\n", gen.index(head, start)) + 3
    return gen[start:end]


STANDINS = r'''
#include <stdio.h>
#include <string.h>
extern "C" __declspec(dllimport) unsigned long __stdcall GetModuleFileNameW(
    void *module, unsigned short *name, unsigned long size);
extern "C" __declspec(dllimport) int __stdcall CreateDirectoryW(const unsigned short *name, void *security);
extern "C" __declspec(dllimport) int __stdcall RemoveDirectoryW(const unsigned short *name);
extern "C" __declspec(dllimport) int __stdcall SetFileAttributesW(const unsigned short *name, unsigned long attributes);
enum StringId { kNoString = 0 };
static int gLastString, gMessages, gLastMessage, gSaves;
class theStringManager {
public:
    static theStringManager *Get() { static theStringManager s; return &s; }
    char *GetString(StringId id) { static char b[4]; gLastString = (int)id; return b; }
};
static void VF2ReviveMessage(void *, const char *) { ++gMessages; gLastMessage = gLastString; }
// Pick an Event's refund box (a Windows box, in the Pick an Event block): the Cannot line, with the price filled in
static int gRefundPaid;
static bool VF2PickRefundMessage(int paid) { ++gMessages; gLastMessage = 0x2002; gRefundPaid = paid; return true; }
struct TestMoney { long total; void Adjust(float v, bool) { total += (long)v; } };
static TestMoney Money;
class theGameState {
public:
    static theGameState *Get() { static theGameState g; return &g; }
    void SaveCurrentGame() { ++gSaves; }
};
static int gSlot = 1;
static const char *gFamily = "Lorna";
static int VF2ReviveCurrentSlot() { return gSlot; }
static const char *__cdecl VF2CustomEventsFamilyName() { return gFamily; }
static int gQueued, gCommunity;
static void __fastcall TestQueueEmail(void *, void *, int message) { if (message == 1) ++gQueued; }
static bool __fastcall TestCommunityPending(void *, void *) { ++gCommunity; return false; }
// the game's event list
static const int kVF2PickEventListEnd = 0x10;
struct TestEvent { int title; int email; };
static TestEvent gStock[0x10];
static void *VF2PickEventList[0x10];
static int VF2PickEventTitleId(void *e) { return ((TestEvent *)e)->title; }
static bool VF2PickEventIsEmail(void *e) { return ((TestEvent *)e)->email != 0; }
// the game's CIslandEvents::Get: builds the list on its first call only (a fresh start has it empty)
static bool gListBuilt = true;
static int gListBuilds;
extern "C" void *__cdecl VF2PickEventIslandEvents() {
    if (!gListBuilt) {
        gListBuilt = true; ++gListBuilds;
        for (int i = 1; i < 0x10; ++i) VF2PickEventList[i] = &gStock[i];
    }
    return gStock;
}
static bool gCan = true;
static int gFired = -1, gLogged = -1;
static bool gFiredForced;
static bool VF2PickEventCall(void *, int index, bool test, bool force = false) {
    if (!gCan && !force) return false; if (!test) { gFired = index; gFiredForced = force; } return true;
}
static bool VF2PickEventFire(void *scene, int index, bool force = false) { return VF2PickEventCall(scene, index, false, force); }
static void VF2PickEventLog(int paid) { gLogged = paid; }
// the Family History log's purchase records (VF2PurchaseLog, with Pick an Event): the last one, and how many
enum { kVF2PurchaseCancelled = 0, kVF2PurchaseRefused = 1, kVF2PurchaseRefunded = 2 };
static const char *gVF2PendingWhy = "it could not happen now";
static int gBought, gBoughtWhat, gBoughtKind, gBoughtPrice, gBoughtBack, gBoughtTitle;
static char gBoughtItem[80], gBoughtHow[200];
static void VF2PurchaseLog(int what, const char *item, const char *event, int kind, int price, int back, const char *how) {
    ++gBought; gBoughtWhat = what; gBoughtKind = kind; gBoughtPrice = price; gBoughtBack = back;
    gBoughtTitle = event ? gLastString : 0;       // the string the title was read from (its id)
    strncpy_s(gBoughtItem, sizeof gBoughtItem, item, _TRUNCATE);
    strncpy_s(gBoughtHow, sizeof gBoughtHow, how, _TRUNCATE);
}
// the DLL
static const int gMoreKind[4] = { 1, 2, 2, 1 };
static int gMorePlayed = -1, gCustomPlayed = -1, gNatural;
static int gCustomFp[4] = { 0x200, 0x201, 0x202, 0x203 }, gCustomCount = 4;
static int VF2MoreEventsCall(const char *name, int v, int missing) {
    if (!strcmp(name, "B200CustomEvents_MoreIndex")) return v >= 0 && v < 4 ? v : -1;
    if (!strcmp(name, "B200CustomEvents_MoreKind")) return v >= 0 && v < 4 ? gMoreKind[v] : 0;
    if (!strcmp(name, "B200CustomEvents_MoreCan")) return gCan ? 1 : 0;
    if (!strcmp(name, "B200CustomEvents_MoreCheck")) return v >= 0 && v < 4 ? 0x100 + v : 0;
    if (!strcmp(name, "B200CustomEvents_MorePlayIndex")) { gMorePlayed = v; return 1; }
    if (!strcmp(name, "B200CustomEvents_CustomCheck")) return v >= 0 && v < gCustomCount ? gCustomFp[v] : 0;
    if (!strcmp(name, "B200CustomEvents_CustomFind")) {
        for (int i = 0; i < gCustomCount; ++i) if (gCustomFp[i] == v) return i;
        return -1;
    }
    if (!strcmp(name, "B200CustomEvents_CustomPlay")) { gCustomPlayed = v; return 1; }
    return missing;
}
static int VF2MoreEventsNatural(int) { ++gNatural; return 0; }
typedef bool (__fastcall *VF2PickEventFireFn)(void *events, void *unused, void *scene, bool test);
typedef bool (__fastcall *VF2PickEventFireEmailFn)(void *events, void *unused, void *scene);
static int gStockEmail;
static bool __fastcall TestFireEmail(void *, void *, void *) { ++gStockEmail; return true; }
static bool __fastcall TestFireEvent(void *, void *, void *, bool) { return false; }
static void *gVF2EventScene = 0;
static void *gScene = (void *)0x4321;
extern "C" void *__cdecl VF2EventPopupMainScene() { return gScene; }
extern "C" void *__cdecl VF2ReviveStoreScene() { return (void *)0x77; }
extern "C" int __cdecl VF2ApplyPriceMultiplier(int price) { return price; }
extern "C" volatile unsigned char gVF2FreeGuaranteedCheats = 0;
static void *gVF2CustomEventsModule = (void *)1;
static int gChosen, gChooseWhy;
static int __cdecl TestChoose() { return gChosen; }
static int __cdecl TestChooseWhy() { return gChooseWhy; }
// the Custom Event editor's DLL (the area 1 spec): ChooseFor gets the price; Said tells how the purchase ended
static bool gEditorDll;
static int gChooseForPaid = -99, gSaidQueued = -1, gSaidPaid = -1, gSaids;
static int __cdecl TestChooseFor(int paid) { gChooseForPaid = paid; return gChosen; }
static int __cdecl TestSaid(int queued, int paid) { ++gSaids; gSaidQueued = queued; gSaidPaid = paid; return 1; }
static void *TestGetProc(const char *name) {
    if (!strcmp(name, "B200CustomEvents_ChooseWhy")) return (void *)&TestChooseWhy;
    if (!strcmp(name, "B200CustomEvents_ChooseFor")) return gEditorDll ? (void *)&TestChooseFor : 0;
    if (!strcmp(name, "B200CustomEvents_Said")) return gEditorDll ? (void *)&TestSaid : 0;
    return (void *)&TestChoose;
}
'''

MAIN = r'''
static int gFailures;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); ++gFailures; } } while (0)
static const unsigned short kFile[] = { 'P','e','n','d','i','n','g',' ','E','v','e','n','t','s','.','d','a','t',0 };
static bool FileThere() { return GetFileAttributesW(kFile) != 0xFFFFFFFFu; }
static void Restart() {          // the game quits and starts again: only the file is left
    gVF2PendingLoaded = false; gVF2PendingCount = 0; gVF2PendingKeySlot = -1; gVF2PendingRetryWait = 0;
}
static void Reset() {
    DeleteFileW(kFile); Restart();
    gSlot = 1; gFamily = "Lorna"; gCan = true; gFired = gLogged = gMorePlayed = gCustomPlayed = -1;
    gQueued = gCommunity = gNatural = gStockEmail = gMessages = gLastMessage = gSaves = 0; Money.total = 0;
    gBought = 0; gBoughtItem[0] = gBoughtHow[0] = 0;
    for (int i = 1; i < 0x10; ++i) { gStock[i].title = 0x500 + i; gStock[i].email = i >= 8; VF2PickEventList[i] = &gStock[i]; }
    for (int i = 0; i < 4; ++i) gCustomFp[i] = 0x200 + i;
    gCustomCount = 4;
}
int main() {
    // A popup pick waits for the store to close, survives a restart, and plays only for its own save and family.
    Reset();
    CHECK(VF2PendingAddPick((void *)0x77, 7, 0x10, 2000, false));
    CHECK(gFired == -1 && gQueued == 0 && FileThere());          // nothing in the store
    Restart();
    gSlot = 2;
    VF2EventsDeliverPending(0, 0);
    CHECK(gFired == -1 && gCommunity == 1);                       // another save: not its pick
    gSlot = 1; gFamily = "Other";
    VF2EventsDeliverPending(0, 0);
    CHECK(gFired == -1);                                          // another family in the same slot: not its pick
    gFamily = "Lorna";
    VF2EventsDeliverPending(0, 0);
    CHECK(gFired == 7 && gLogged == 2000 && Money.total == 0 && gSaves == 1 && gCommunity == 3);
    CHECK(gBought == 0);                                          // delivered: its own record, no purchase record
    CHECK(!FileThere() && gVF2PendingCount == 0);                 // played: gone
    VF2EventsDeliverPending(0, 0);
    CHECK(gSaves == 1);                                           // once only

    // A pick bought with the override is kept as such (Pending Events.dat), survives a restart and plays forced, even
    // though the game's own test still says no; one bought without it is never forced
    Reset();
    gFiredForced = false;
    CHECK(VF2PendingAddPick((void *)0x77, 7, 0x10, 2000, true) && FileThere());
    Restart();
    gCan = false;
    VF2EventsDeliverPending(0, 0);
    CHECK(gFired == 7 && gFiredForced && gLogged == 2000 && Money.total == 0 && !FileThere());
    Reset();
    gFiredForced = false;
    CHECK(VF2PendingAddPick((void *)0x77, 7, 0x10, 2000, false));
    gCan = false;
    VF2EventsDeliverPending(0, 0);
    CHECK(gFired == -1 && !gFiredForced && Money.total == 2000 && gBoughtWhat == kVF2PurchaseRefunded);

    // An e-mail pick is the game's own e-mail: it waits for the computer, not for the next update.
    Reset();
    CHECK(VF2PendingAddPick((void *)0x77, 9, 0x10, 2000, false));
    CHECK(gQueued == 1 && gFired == -1);
    VF2EventsDeliverPending(0, 0);
    CHECK(gFired == -1);
    CHECK(VF2MoreEventsFireEmailEvent(0, 0, gScene));
    CHECK(gFired == 9 && gLogged == 2000 && gNatural == 0 && gStockEmail == 0);
    CHECK(VF2MoreEventsFireEmailEvent(0, 0, gScene));
    CHECK(gNatural == 1 && gStockEmail == 1);                     // the next e-mail is the game's own again

    // Playing another save, then this one again, puts its waiting e-mail back in the game's own e-mail queue.
    Reset();
    CHECK(VF2PendingAddPick((void *)0x77, 9, 0x10, 2000, false) && gQueued == 1);
    Restart();
    gSlot = 3; VF2EventsDeliverPending(0, 0); CHECK(gQueued == 1);
    gSlot = 1; VF2EventsDeliverPending(0, 0); CHECK(gQueued == 2);

    // The game's list changed (another event in that place): the money comes back, nothing plays.
    Reset();
    CHECK(VF2PendingAddPick((void *)0x77, 7, 0x10, 2000, false));
    gStock[7].title = 0x999;
    VF2EventsDeliverPending(0, 0);
    CHECK(gFired == -1 && Money.total == 2000 && gMessages == 1 && gLastMessage == 0x2002 && gRefundPaid == 2000 && gLogged == -1);
    // ... and the Family History log says so: the event it was bought as, the money given back, why
    CHECK(gBought == 1 && gBoughtWhat == kVF2PurchaseRefunded && !strcmp(gBoughtItem, "Pick an Event"));
    CHECK(gBoughtTitle == 0x507 && gBoughtKind == 0 && gBoughtPrice == 2000 && gBoughtBack == 2000);
    CHECK(!strcmp(gBoughtHow, "It could not happen when it was due."));
    // an e-mail pick that can't happen when it is read: the same, and why
    Reset();
    CHECK(VF2PendingAddPick((void *)0x77, 9, 0x10, 2000, false));
    gStock[9].title = 0x999;
    CHECK(VF2MoreEventsFireEmailEvent(0, 0, gScene));
    CHECK(Money.total == 2000 && gBought == 1 && gBoughtTitle == 0x509 && gBoughtKind == 1);
    CHECK(!strcmp(gBoughtHow, "It could not happen when its e-mail was read."));

    // A pick that can't happen now is not kept (the purchase gives the money back at once, and logs why).
    Reset();
    gCan = false;
    CHECK(!VF2PendingAddPick((void *)0x77, 7, 0x10, 2000, false) && !FileThere());
    CHECK(!strcmp(gVF2PendingWhy, "It could not happen right now."));

    // More Events: kept by its own number and fingerprint; an e-mail kind waits for the computer.
    Reset();
    CHECK(VF2PendingAddPick((void *)0x77, 0x10 + 1, 0x10, 500, false) && gQueued == 0);
    CHECK(VF2PendingAddPick((void *)0x77, 0x10 + 3, 0x10, 600, false) && gQueued == 1);
    VF2EventsDeliverPending(0, 0);
    CHECK(gMorePlayed == 1 && gLogged == 500);
    CHECK(VF2MoreEventsFireEmailEvent(0, 0, gScene) && gMorePlayed == 3 && gLogged == 600);

    // Custom Events: found again by its fingerprint after the player's folder changed; gone: the money comes back.
    Reset();
    gChosen = 3;                                                  // the third in the list (number 2)
    VF2PurchaseCustomEvent();
    CHECK(gCustomPlayed == -1 && Money.total == 0 && gVF2PendingCount == 1);
    gCustomFp[0] = 0x202; gCustomFp[2] = 0x200;                  // an earlier file added: it is number 0 now
    VF2EventsDeliverPending(0, 0);
    CHECK(gCustomPlayed == 0 && gMessages == 0);
    VF2PurchaseCustomEvent();
    for (int i = 0; i < 4; ++i) gCustomFp[i] = 0x2F0 + i;         // that event was deleted from the folder
    gCustomPlayed = -1;
    VF2EventsDeliverPending(0, 0);
    CHECK(gCustomPlayed == -1 && Money.total == 2000 && gMessages == 1 && gLastMessage == 0x2001);
    CHECK(gBought == 1 && gBoughtWhat == kVF2PurchaseRefunded && !strcmp(gBoughtItem, "Custom Events"));
    CHECK(gBoughtTitle == 0 && gBoughtPrice == 2000 && gBoughtBack == 2000);
    CHECK(!strcmp(gBoughtHow, "It could not happen when it was due."));
    gChosen = 0;                                                  // nothing picked: the money back at once
    VF2PurchaseCustomEvent();
    CHECK(Money.total == 4000 && gVF2PendingCount == 0);
    CHECK(gBought == 2 && gBoughtWhat == kVF2PurchaseCancelled && !strcmp(gBoughtItem, "Custom Events"));
    CHECK(gBoughtBack == 2000 && !strcmp(gBoughtHow, "Cancel, Esc or the window's X"));
    // the reviewer on #669: none picked for another reason says that reason, never "Cancel"
    gChooseWhy = 1; VF2PurchaseCustomEvent();                     // nothing to pick in the list
    CHECK(gBought == 3 && gBoughtWhat == kVF2PurchaseCancelled);
    CHECK(!strcmp(gBoughtHow, "Cancel, Esc or the window's X, with no event to pick"));
    gChooseWhy = 2; VF2PurchaseCustomEvent();                     // the list's window could not be made
    CHECK(gBought == 4 && gBoughtWhat == kVF2PurchaseRefunded && !strcmp(gBoughtHow, "the list could not be shown"));
    gChooseWhy = 3; VF2PurchaseCustomEvent();                     // the DLL was not started
    CHECK(gBought == 5 && gBoughtWhat == kVF2PurchaseRefunded);
    CHECK(!strcmp(gBoughtHow, "the Custom Events DLL was not started"));
    CHECK(Money.total == 10000);
    gChooseWhy = 0;

    // The Custom Event editor's DLL (the area 1 spec): it gets the price for its own price question; queued, it says
    // "on its way"; none queued, it says the money was given back (never the game's "Nothing was charged.").
    Reset();
    gEditorDll = true;
    gChosen = 2;
    VF2PurchaseCustomEvent();
    CHECK(gChooseForPaid == 2000 && gVF2PendingCount == 1 && Money.total == 0);
    CHECK(gSaids == 1 && gSaidQueued == 1 && gSaidPaid == 2000 && gMessages == 0 && gBought == 0);
    gChosen = 0;
    // the reviewer on #679: the editor's reasons are sentences
    static const char *const kHow[] = { "The player pressed No on the price question.",
                                        "The player pressed Cancel on the question to go on at their own risk.",
                                        "The Content Filters keep the event's sickness out (F08)." };
    for (int why = 4; why <= 6; ++why) {
        gChooseWhy = why;
        VF2PurchaseCustomEvent();
        CHECK(gSaidQueued == 0 && gSaidPaid == 2000 && gMessages == 0);      // the DLL's box, not the game's message
        CHECK(gBoughtWhat == (why == 6 ? kVF2PurchaseRefused : kVF2PurchaseCancelled) && gBoughtBack == 2000);
        CHECK(!strcmp(gBoughtHow, kHow[why - 4]));
    }
    CHECK(gSaids == 4 && Money.total == 6000 && gVF2PendingCount == 1);
    // the queued one is gone when it is due: the money back, and the DLL says so (not "Nothing was charged.")
    for (int i = 0; i < 4; ++i) gCustomFp[i] = 0x2F0 + i;
    gChooseWhy = 0;
    VF2EventsDeliverPending(0, 0);
    CHECK(gSaids == 5 && gSaidQueued == 2 && gSaidPaid == 2000 && gMessages == 0 && Money.total == 8000);
    CHECK(gBoughtWhat == kVF2PurchaseRefunded && !strcmp(gBoughtHow, "It could not happen when it was due."));
    gEditorDll = false; gSaids = 0; gChooseForPaid = -99;

    // The reviewer on #679: with 32 bought events waiting, the editor never opens (nothing written for nothing).
    Reset();
    gEditorDll = true;
    for (int i = 0; i < kVF2PendingMax; ++i) CHECK(VF2PendingAddPick((void *)0x77, 7, 0x10, 0, false));
    CHECK(gVF2PendingCount == kVF2PendingMax);
    Money.total = -2000;                                          // the store took the price
    VF2PurchaseCustomEvent();
    CHECK(gChooseForPaid == -99 && gVF2PendingCount == kVF2PendingMax);   // the editor was not opened
    CHECK(Money.total == 0 && gSaids == 1 && gSaidQueued == 3 && gSaidPaid == 2000 && gMessages == 0);
    CHECK(gBought == 1 && gBoughtWhat == kVF2PurchaseRefused && gBoughtBack == 2000);
    CHECK(!strcmp(gBoughtHow, "32 bought events already wait to happen, so the Custom Event window was not opened."));
    gEditorDll = false; gSaids = 0; gChooseForPaid = -99;

    // The pick can't be written to disk: it is not kept (the purchase refunds), nothing is left behind.
    Reset();
    static const unsigned short kTemporary[] = { 'P','e','n','d','i','n','g',' ','E','v','e','n','t','s','.','d','a','t','.','t','m','p',0 };
    CHECK(CreateDirectoryW(kTemporary, 0) != 0);                  // the temporary file can't be made
    CHECK(!VF2PendingAddPick((void *)0x77, 7, 0x10, 2000, false));
    CHECK(gVF2PendingCount == 0 && !FileThere());
    CHECK(strstr(gVF2PendingWhy, "Pending Events.dat could not be written") != 0);
    Restart(); VF2EventsDeliverPending(0, 0); CHECK(gFired == -1);
    gChosen = 2; Money.total = -2000; gMessages = 0;             // a Custom Events purchase: refunded, not kept
    VF2PurchaseCustomEvent();
    CHECK(Money.total == 0 && gMessages == 1 && gVF2PendingCount == 0 && !FileThere());
    CHECK(gBought == 1 && gBoughtWhat == kVF2PurchaseRefunded && gBoughtBack == 2000);
    CHECK(strstr(gBoughtHow, "Pending Events.dat could not be written") != 0);
    RemoveDirectoryW(kTemporary);

    // A paid pick never plays twice and is never lost: it is written off the file BEFORE it plays; when that write
    // fails it stays waiting (in memory and on disk) and is tried again later.
    Reset();
    CHECK(VF2PendingAddPick((void *)0x77, 7, 0x10, 2000, false) && FileThere());
    CHECK(SetFileAttributesW(kFile, 1) != 0);                     // read-only: can't be rewritten or deleted now
    VF2EventsDeliverPending(0, 0);
    CHECK(gFired == -1 && gVF2PendingCount == 1 && FileThere() && Money.total == 0 && gMessages == 0);
    SetFileAttributesW(kFile, 0x80);                              // writable again ...
    VF2EventsDeliverPending(0, 0);
    CHECK(gFired == -1);                                          // ... but not every frame: it waits a little
    for (int i = 0; i < kVF2PendingRetryCalls && gFired == -1; ++i) VF2EventsDeliverPending(0, 0);
    CHECK(gFired == 7 && gLogged == 2000 && gVF2PendingCount == 0 && !FileThere());
    gFired = -1;
    Restart(); VF2EventsDeliverPending(0, 0);
    CHECK(gFired == -1);                                          // a restart never plays it again
    // a quit while the file couldn't be rewritten: the pick is still there after the restart (never lost)
    Reset();
    CHECK(VF2PendingAddPick((void *)0x77, 7, 0x10, 2000, false));
    CHECK(SetFileAttributesW(kFile, 1) != 0);
    VF2EventsDeliverPending(0, 0);
    CHECK(gFired == -1);
    SetFileAttributesW(kFile, 0x80);
    Restart(); VF2EventsDeliverPending(0, 0);
    CHECK(gFired == 7 && !FileThere());
    // an e-mail pick read while the file can't be rewritten: not played, its e-mail comes again; then it plays once
    Reset();
    CHECK(VF2PendingAddPick((void *)0x77, 9, 0x10, 2000, false) && gQueued == 1);
    CHECK(SetFileAttributesW(kFile, 1) != 0);
    CHECK(VF2MoreEventsFireEmailEvent(0, 0, gScene));
    CHECK(gFired == -1 && gQueued == 2 && gVF2PendingCount == 1 && FileThere() && gStockEmail == 1);
    SetFileAttributesW(kFile, 0x80);
    gVF2PendingRetryWait = 0;
    CHECK(VF2MoreEventsFireEmailEvent(0, 0, gScene));
    CHECK(gFired == 9 && gVF2PendingCount == 0 && !FileThere());
    gFired = -1;
    Restart(); CHECK(VF2MoreEventsFireEmailEvent(0, 0, gScene)); CHECK(gFired == -1);

    // Pick an Event on, Custom Events off: after a restart nothing has built the game's event list yet when the
    // first update delivers a waiting stock pick. It is built first; the pick plays once (Codex on #611).
    Reset();
    gVF2CustomEventsModule = 0;
    CHECK(VF2PendingAddPick((void *)0x77, 7, 0x10, 2000, false) && FileThere());
    Restart();
    for (int i = 0; i < 0x10; ++i) VF2PickEventList[i] = 0;      // a fresh start: the list is empty until Get
    gListBuilt = false; gListBuilds = 0;
    VF2EventsDeliverPending(0, 0);
    CHECK(gListBuilds == 1 && gFired == 7 && gLogged == 2000 && Money.total == 0 && gMessages == 0 && !FileThere());
    gFired = -1;
    Restart(); VF2EventsDeliverPending(0, 0);
    CHECK(gFired == -1);
    gVF2CustomEventsModule = (void *)1;

    // A damaged file is ignored, never read as picks.
    Reset();
    void *file = CreateFileW(kFile, 0x40000000u, 0, 0, 2, 0x80, 0);
    unsigned long done = 0;
    WriteFile(file, "VF2PE\x01\x00\x00\x50\x00\x00\x00junk", 16, &done, 0);
    CloseHandle(file);
    Restart(); VF2EventsDeliverPending(0, 0);
    CHECK(gVF2PendingCount == 0 && gFired == -1);
    DeleteFileW(kFile);

    printf("== %d failure(s) ==\n", gFailures);
    return gFailures ? 1 : 0;
}
'''


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    out = tmp_path_factory.mktemp("pending")
    text = block()
    text = text.replace('#pragma comment(linker, "/alternatename:', "// (alternatename) ")
    for decl in ('extern "C" void __cdecl VF2PendingQueueEmailSymbol();',
                 'extern "C" void __cdecl VF2PendingCommunityPendingSymbol();'):
        assert decl in text
        text = text.replace(decl, "")
    for symbol, impl in (("VF2PendingQueueEmailSymbol", "TestQueueEmail"),
                         ("VF2PendingCommunityPendingSymbol", "TestCommunityPending"),
                         ("VF2PickEventFireEmailEventSymbol", "TestFireEmail"),
                         ("VF2PickEventFireEventSymbol", "TestFireEvent")):
        assert f"(void *)&{symbol}" in text, symbol
        text = text.replace(f"(void *)&{symbol}", f"(void *)&{impl}")
    choose = 'GetProcAddress(gVF2CustomEventsModule, "B200CustomEvents_Choose")'
    assert choose in text
    text = text.replace(choose, 'TestGetProc("B200CustomEvents_Choose")')
    for export in ("B200CustomEvents_ChooseWhy", "B200CustomEvents_ChooseFor", "B200CustomEvents_Said"):
        call = f'GetProcAddress(gVF2CustomEventsModule, "{export}")'
        assert call in text, export
        text = text.replace(call, f'TestGetProc("{export}")')
    for key, value in (("__VF2_PENDING_EVENTS_RELATIVE_PATH__", "Pending Events.dat"),
                       ("__VF2_CUSTOM_EVENTS_NONE_STRING_ID__", "0x2001"),
                       ("__VF2_PICK_EVENT_CANNOT_STRING_ID__", "0x2002"),
                       ("__VF2_CUSTOM_EVENTS_PRICE__", "2000")):
        text = text.replace(key, value)
    assert not re.findall(r"__VF2_[A-Z0-9_]+__", text)
    (out / "pending.cpp").write_text(STANDINS + text + MAIN, encoding="utf-8")
    run = subprocess.run(f'"{VCVARS}" >nul && cl /nologo /EHsc /W4 /WX /wd4100 /wd4505 pending.cpp '
                         f'/Fe:pending.exe /link kernel32.lib',
                         shell=True, cwd=out, capture_output=True, text=True)
    assert run.returncode == 0 and (out / "pending.exe").is_file(), run.stdout + run.stderr
    return out / "pending.exe"


def test_patching_the_same_folder_again_keeps_the_paid_picks(tmp_path):
    """Pending Events.dat holds picks the player has already paid for (the VV-to-VF porting audit, 2026-12-10): patching
    the same modded folder again must keep it, or every waiting pick is lost with its money (nothing refunds it). The
    rest of the patcher's own files still go, as before; the Unicode Font folder is kept as before."""
    import argparse
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "work"))
    import offline_vf2_patcher as patcher
    import patch_mobile_furniture_pack as G
    assert G.PENDING_EVENTS_FILE_NAME == "Pending Events.dat" == patcher.PENDING_EVENTS_ON_REFRESH
    assert G.TIME_CONTROLS_PATCHER_FOLDER == patcher.KEPT_ON_REFRESH[0]
    game = tmp_path / "game"
    game.mkdir()
    (game / "Virtual Families 2.exe").write_bytes(b"MZ")
    args = argparse.Namespace(json=False, quiet=True)
    picks = b"VF2PE\x01\x00\x00" + b"\x01\x00\x00\x00" + bytes(60)
    for with_font in (False, True):
        out = tmp_path / f"VF2-Modded-{int(with_font)}"
        (out / patcher.DEFAULT_BACKUP_ROOT).mkdir(parents=True)
        files = out / G.TIME_CONTROLS_PATCHER_FOLDER
        files.mkdir()
        (files / G.PENDING_EVENTS_FILE_NAME).write_bytes(picks)
        (files / "Custom Events.dat").write_bytes(b"old")
        if with_font:
            (files / "Unicode Font").mkdir()
            (files / "Unicode Font" / "Unicode Font.ini").write_bytes(b"font")
        patcher.prepare_output_dir(game, out, set(), args)
        assert (files / G.PENDING_EVENTS_FILE_NAME).read_bytes() == picks, with_font
        assert not (files / "Custom Events.dat").exists(), with_font
        assert (files / "Unicode Font" / "Unicode Font.ini").is_file() == with_font
    # with nothing kept, the patcher's folder goes as before
    out = tmp_path / "VF2-Modded-none"
    (out / patcher.DEFAULT_BACKUP_ROOT).mkdir(parents=True)
    (out / G.TIME_CONTROLS_PATCHER_FOLDER).mkdir()
    (out / G.TIME_CONTROLS_PATCHER_FOLDER / "x.dll").write_bytes(b"x")
    patcher.prepare_output_dir(game, out, set(), args)
    assert not (out / G.TIME_CONTROLS_PATCHER_FOLDER).exists()


def test_picked_events_wait_and_play_where_the_game_shows_them(harness):
    r = subprocess.run([str(harness)], cwd=harness.parent, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "== 0 failure(s) ==" in r.stdout, r.stdout + r.stderr
