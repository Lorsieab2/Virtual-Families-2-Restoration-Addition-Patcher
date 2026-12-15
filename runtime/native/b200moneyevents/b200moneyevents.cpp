// vf2moneyevents_b200.dll -- "Random Events Scale With Money", a companion DLL for the B200 Virtual Families 2
// executable. One feature, one DLL (the Virtual Families 1 patcher's EventsScaleWithMoney, native/vf1fun/
// money_events.inc; the Virtual Villagers Fun Patcher's "Island Events Scale With Stored Food and Tech Points" with the
// family's money as the stored amount; the owner's decision Q55, "Scale by money only", 2026-12-15).
//
// THE RULE (Scaled). A Random Event's money gain or loss becomes the game's own amount plus a tenth of the family's
// money at that moment (whole dollars, rounded down; none when the money is $0 or less), never less than the game's
// own amount, with its own sign; $0 stays $0; the sum is kept within a 32-bit int. The money is the CMoney balance
// (the double at CMoney+0), read after CMoney::UpdateInterest, as the game reads it.
//
// WHICH AMOUNTS (b200moneyevents_sites.h kMeEvents, from runtime/b200_money_events_sites.py): the award (+0Ch) of the
// game's own events whose words print it, when the dialog opens (after its CalcAward, before the words are composed)
// or when its paying choice is clicked (after its result text, before those words are composed), so the popup shows the
// scaled amount and the event's ImpactGame gives or takes exactly that; and The Broken Window's rolled amount at its
// own money call. An event is one of the game's own only when it is an entry of CIslandEvents::mEventList, so a
// Custom Event or a More Event never is. More Events' money is scaled by vf2customevents_b200.dll through
// B200MoneyEvents_Scale; Custom Events keep their own amounts. A price the words name as a number stays the game's.
//
// HOW. The DLL holds NO game address: it searches the live executable for the pinned runs, reads the CMoney global,
// mEventList and its count, CMoney::UpdateInterest, the money call and ComposeStringFromTemplate out of them, checks
// that every run agrees, and only then retargets three calls, all or none: the dialog constructor's description
// compose, HandleMessage's result compose and The Broken Window's money call. Each handler does its part and then
// calls what the call called before. The money routine itself is never changed. Nothing is saved.
//
// *** NOT PROVEN ***: the pins come from the desktop IslandEvents.obj (ME_PROVEN 0); the B200 and B209 core
// executables must prove them (runtime/tools/gen_b200_money_events_sites.py --exe) before this DLL ships.
//
// Loaded by vf2history_b200.dll (the Family History log's DLL) while vf2moneyevents.ini beside it says [Patches]
// EventsScaleWithMoney=1; that DLL calls B200MoneyEvents_Startup once, before the game loop starts.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include "b200moneyevents_sites.h"

struct MoneyStatus {
    unsigned magic, version;
    unsigned installed;     // the three calls retargeted
    unsigned refused;       // a pin not found once, a derivation that disagrees, or a call not the game's: nothing written
    unsigned scaled;        // amounts scaled since the game started (a count, for the log)
};
extern "C" __declspec(dllexport) volatile MoneyStatus B200MoneyEvents_Status = { ME_STATUS_MAGIC, 1u, 0, 0, 0 };

typedef void(__thiscall *ComposeFn)(void *dialog, unsigned id);
typedef void(__thiscall *MoneyCallFn)(void *money, float amount, int earned);
typedef void(__thiscall *UpdateInterestFn)(void *money);
typedef unsigned(__thiscall *DescriptionFn)(void *event);

static bool gInstalled;
static unsigned char *gMoney;          // the CMoney global
static void *const *gEventList;        // CIslandEvents::mEventList
static unsigned gEventCount;
static UpdateInterestFn gUpdateInterest;
static ComposeFn gCompose;             // what the two compose calls called
static MoneyCallFn gMoneyCall;         // what The Broken Window's money call called

// ================================================================ the rule
// The family's money in whole dollars (rounded down; 0 when it is $0 or less).
static long long Money() {
    if (!gMoney || !gUpdateInterest) return 0;
    gUpdateInterest(gMoney);
    double money = *(const double *)gMoney;
    if (!(money > 0.0)) return 0;
    if (money > 9.0e15) return 9000000000000000LL;
    return (long long)money;
}

// `amount` plus a tenth of the family's money, never less than `amount`, with its own sign; 0 stays 0.
static int Scaled(int amount) {
    if (amount == 0) return 0;
    long long tenth = Money() / 10;
    long long out = amount > 0 ? (long long)amount + tenth : (long long)amount - tenth;
    if (out > 0x7FFFFFFFLL) out = 0x7FFFFFFFLL;
    if (out < -0x7FFFFFFFLL - 1) out = -0x7FFFFFFFLL - 1;
    if (out != amount) ++B200MoneyEvents_Status.scaled;
    return (int)out;
}

// When the game's own event `event` has its award scaled (ME_OPEN / ME_CLICK / ME_CLAMP), 0 for none.
static unsigned RuleFor(void *event) {
    if (!event || !gEventList) return 0;
    bool own = false;
    for (unsigned i = 0; i < gEventCount && !own; ++i) own = gEventList[i] == event;
    if (!own) return 0;                          // a Custom Event's or More Event's popup
    void *const *vtable = *(void *const *const *)event;
    unsigned id = ((DescriptionFn)vtable[ME_EVENT_DESCRIPTION_VSLOT / 4])(event);
    for (unsigned k = 0; k < sizeof(kMeEvents) / sizeof(kMeEvents[0]); ++k)
        if (kMeEvents[k].description == id) return kMeEvents[k].when;
    return 0;
}

static void ScaleAward(unsigned char *dialog, unsigned when) {
    void *event = *(void **)(dialog + ME_DIALOG_EVENT);
    unsigned rule = RuleFor(event);
    if (!(rule & when)) return;
    int *award = (int *)((unsigned char *)event + ME_EVENT_AWARD);
    int scaled = Scaled(*award);
    if ((rule & ME_CLAMP) && scaled > 0 && (long long)scaled > Money()) scaled = (int)Money();   // the bill's own rule
    *award = scaled;
}

// ================================================================ the three handlers
// The dialog constructor's ComposeStringFromTemplate(description): CalcAward has just set the award.
static void __fastcall OpenCompose(unsigned char *dialog, void *, unsigned id) {
    ScaleAward(dialog, ME_OPEN);
    gCompose(dialog, id);
}

// HandleMessage's ComposeStringFromTemplate(result): choice A (0) or B (1) was clicked and the event's CalcAward(choice)
// and result text have just set the award: ME_CLICK events give or take it on choice A, ME_CLICK_B events on B.
static void __fastcall ClickCompose(unsigned char *dialog, void *, unsigned id) {
    int choice = *(const int *)(dialog + ME_DIALOG_CHOICE);
    if (choice == 0) ScaleAward(dialog, ME_CLICK);
    else if (choice == 1) ScaleAward(dialog, ME_CLICK_B);
    gCompose(dialog, id);
}

// The Broken Window's money call: rand(30) + 1 dollars, never shown.
static void __fastcall WindowPay(void *money, void *, float amount, int earned) {
    gMoneyCall(money, (float)Scaled((int)amount), earned);
}

// ================================================================ finding the game
static unsigned gCodeBase[8], gCodeSize[8], gCodeCount;
static unsigned gPin[ME_PIN_COUNT];

// How often the run is in the executable's code sections (stops at 2); *where the first.
static unsigned CountRun(const MoneyPin &p, unsigned *where) {
    unsigned key = 0;
    while (key < p.len && p.mask[key]) ++key;
    if (key == p.len) return 0;
    unsigned hits = 0;
    for (unsigned r = 0; r < gCodeCount && hits < 2; ++r) {
        const unsigned char *base = (const unsigned char *)gCodeBase[r];
        for (unsigned pos = 0; pos + p.len <= gCodeSize[r] && hits < 2; ++pos) {
            if (base[pos + key] != p.bytes[key]) continue;
            bool same = true;
            for (unsigned i = 0; i < p.len && same; ++i) same = p.mask[i] || base[pos + i] == p.bytes[i];
            if (!same) continue;
            if (!hits) *where = (unsigned)(base + pos);
            ++hits;
        }
    }
    return hits;
}

static unsigned Dword(unsigned at) { return *(const unsigned *)at; }
static unsigned CallTarget(unsigned at) { return at + 5 + *(const unsigned *)(at + 1); }

static bool InCode(unsigned at) {
    for (unsigned r = 0; r < gCodeCount; ++r)
        if (at >= gCodeBase[r] && at < gCodeBase[r] + gCodeSize[r]) return true;
    return false;
}

// Every pin exactly once and every derivation agreeing. Nothing is written.
static bool Resolve() {
    HMODULE exe = GetModuleHandleW(0);
    if (!exe) return false;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)((const unsigned char *)exe
                                                                + ((const IMAGE_DOS_HEADER *)exe)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    gCodeCount = 0;
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections && gCodeCount < 8; ++i) {
        if (!(s[i].Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
        gCodeBase[gCodeCount] = (unsigned)exe + s[i].VirtualAddress;
        gCodeSize[gCodeCount] = s[i].Misc.VirtualSize ? s[i].Misc.VirtualSize : s[i].SizeOfRawData;
        ++gCodeCount;
    }
    for (unsigned k = 0; k < ME_PIN_COUNT; ++k)
        if (CountRun(kMePins[k], &gPin[k]) != 1) return false;
    // the CMoney global, the same in every run that names it
    unsigned money = Dword(gPin[ME_PIN_EV_SCOUT_PAY] + ME_SCOUT_MONEY_FIELD);
    if (Dword(gPin[ME_PIN_EV_WINDOW_PAY] + ME_WINDOW_MONEY_FIELD) != money) return false;
    for (unsigned k = 0; k < sizeof(kMeBillMoneyFields) / sizeof(kMeBillMoneyFields[0]); ++k)
        if (Dword(gPin[ME_PIN_EV_BILL_MONEY] + kMeBillMoneyFields[k]) != money) return false;
    // mEventList and its count
    unsigned list = Dword(gPin[ME_PIN_IE_EVENT_LIST] + ME_EVENT_LIST_FIELD_A);
    if (Dword(gPin[ME_PIN_IE_EVENT_LIST] + ME_EVENT_LIST_FIELD_B) != list) return false;
    unsigned count = *(const unsigned char *)(gPin[ME_PIN_IE_EVENT_LIST] + ME_EVENT_COUNT_IMM8);
    if (count < 1 || count > ME_EVENT_LIST_MAX) return false;
    // CMoney::UpdateInterest, the money call and the compose routine, each the same wherever it is called
    unsigned interest = CallTarget(gPin[ME_PIN_EV_BILL_MONEY] + ME_BILL_UPDATE_INTEREST_CALL_A);
    if (CallTarget(gPin[ME_PIN_EV_BILL_MONEY] + ME_BILL_UPDATE_INTEREST_CALL_B) != interest) return false;
    unsigned moneyCall = CallTarget(gPin[ME_PIN_EV_SCOUT_PAY] + ME_SCOUT_MONEY_CALL);
    if (CallTarget(gPin[ME_PIN_EV_WINDOW_PAY] + ME_WINDOW_MONEY_CALL) != moneyCall) return false;
    unsigned compose = CallTarget(gPin[ME_PIN_IED_OPEN_COMPOSE] + ME_OPEN_COMPOSE_CALL);
    if (CallTarget(gPin[ME_PIN_IED_CLICK_COMPOSE] + ME_CLICK_COMPOSE_CALL) != compose) return false;
    if (!InCode(interest) || !InCode(moneyCall) || !InCode(compose) || !money || !list) return false;
    gMoney = (unsigned char *)money;
    gEventList = (void *const *)list;
    gEventCount = count;
    gUpdateInterest = (UpdateInterestFn)interest;
    gMoneyCall = (MoneyCallFn)moneyCall;
    gCompose = (ComposeFn)compose;
    return true;
}

static bool Retarget(unsigned at, void *to) {
    DWORD old = 0;
    if (!VirtualProtect((void *)(at + 1), 4, PAGE_EXECUTE_READWRITE, &old)) return false;
    *(unsigned *)(at + 1) = (unsigned)to - (at + 5);
    VirtualProtect((void *)(at + 1), 4, old, &old);
    FlushInstructionCache(GetCurrentProcess(), (void *)at, 5);
    return true;
}

// The three calls, all or none: Resolve has just read each one's target.
static bool Install() {
    const unsigned at[3] = { gPin[ME_PIN_IED_OPEN_COMPOSE] + ME_OPEN_COMPOSE_CALL,
                             gPin[ME_PIN_IED_CLICK_COMPOSE] + ME_CLICK_COMPOSE_CALL,
                             gPin[ME_PIN_EV_WINDOW_PAY] + ME_WINDOW_MONEY_CALL };
    void *const to[3] = { (void *)OpenCompose, (void *)ClickCompose, (void *)WindowPay };
    const unsigned was[3] = { CallTarget(at[0]), CallTarget(at[1]), CallTarget(at[2]) };
    for (unsigned k = 0; k < 3; ++k) {
        if (Retarget(at[k], to[k])) continue;
        while (k--) Retarget(at[k], (void *)was[k]);   // put back the ones already written
        return false;
    }
    return true;
}

// ---------------------------------------------------------------- exports
// Called once by vf2history_b200.dll's startup, on the game's thread. 1 installed; 0 nothing written.
extern "C" __declspec(dllexport) int __cdecl B200MoneyEvents_Startup() {
    if (gInstalled) return 1;
    if (!Resolve() || !Install()) {
        B200MoneyEvents_Status.refused = 1;
        return 0;
    }
    gInstalled = true;
    B200MoneyEvents_Status.installed = 1;
    return 1;
}

// A More Events money effect (vf2customevents_b200.dll): `amount` scaled by the rule while this DLL is installed,
// else `amount` as it is.
extern "C" __declspec(dllexport) int __cdecl B200MoneyEvents_Scale(int amount) {
    return gInstalled ? Scaled(amount) : amount;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
