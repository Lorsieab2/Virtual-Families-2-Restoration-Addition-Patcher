// The test harness of vf2upgrades_b200.dll (tests/test_b200_details_upgrades.py): it keeps 30 villager records laid
// out as CVillager (the fields the DLL reads and writes), the money (a double, as CMoney's balance) with a thiscall
// spend, a message box that answers from a script, and the Family History's exports (it is the "companion" every
// Export of the test build asks). Loads the test build (vf2upgrades_test.dll) from its own folder and runs the
// commands on its command line, printing what happens. Never shipped.
//
//   vf2upgrades_harness.exe <answers> <command> ...
//     answers: one letter for each message box, in order: y OK, n Cancel (once used up: Cancel)
//     set <slot> <field> <value>   age, lived, health, career, pregnant, like0..2, dislike0..2, head, body, sex, active
//     money <dollars>      buy <slot> <row>      chooser <slot> <keys>      newage <row> <units>      dump <slot>
//     prices <percent> <free>   the store's multiplier (percent of the base) and Free and Guaranteed Cheats
//     noprices <free>           no generated price code (no multiplier: the base prices)
//     price <row>               the row's price now        headlook <0|1|2|none|fail>   Head Look's stand-in
//     appearance <slot>         Change Appearance's Buy: the price question (RESULT 1: the chooser opens)
//     store18 <slot>            the store's own Set Age to 18 row, its write replaced by the DLL's (store18raw: as it is)
//     gender fail               Change Sex's file cannot be written   orig <sex> <head> <body>   Original Looks knows it
// Slot 0 is Ann at the start: 35 years (700), health 100, no career, no likes or dislikes, head 3, body 4, male.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "b200upgrades_sites.h"
#include "../b200looks/b200looks_sites.h"

static unsigned char *Villagers;
static double Money[2];
static const char *Answers = "";
static unsigned Spends;

static unsigned char *V(int slot) { return Villagers + (unsigned)slot * LOOKS_VILLAGER_STRIDE; }
static int *F(int slot, unsigned off) { return (int *)(V(slot) + off); }

static void Utf8(const wchar_t *w) {
    char out[4096];
    int n = WideCharToMultiByte(CP_UTF8, 0, w ? w : L"", -1, out, (int)sizeof(out), 0, 0);
    if (n <= 0) out[0] = 0;
    for (char *c = out; *c; ++c)
        if (*c == '\r') *c = ' ';
        else if (*c == '\n') *c = '|';
    fputs(out, stdout);
}

// The money wrapper: thiscall (float amount, bool), ret 8.
static void __fastcall Spend(void *self, void *, float amount, int flag) {
    ++Spends;
    *(double *)self += amount;
    printf("SPEND %.0f flag %d\n", (double)amount, flag);
}

static int __cdecl TestBox(const wchar_t *title, const wchar_t *text, unsigned flags) {
    char a = *Answers ? *Answers++ : 'n';
    printf("BOX [");
    Utf8(title);
    printf("] ");
    Utf8(text);
    bool yesNo = (flags & 0xF) == MB_YESNO, question = (flags & 0xF) == MB_OKCANCEL || yesNo;
    printf(question ? " -> %s\n" : "\n", a == 'y' ? (yesNo ? "Yes" : "OK") : yesNo ? "No" : "Cancel");
    if (yesNo) return a == 'y' ? IDYES : IDNO;
    return question ? (a == 'y' ? IDOK : IDCANCEL) : IDOK;
}

// ---- the Family History stand-in (the DLL's Export finds these in the harness)
extern "C" __declspec(dllexport) void __cdecl B200History_Values(int slot, const wchar_t *how, const int oldv[5],
                                                                const int newv[5]) {
    printf("LOG Values slot %d how ", slot);
    Utf8(how);
    printf(" old %d %d %d %d %d new %d %d %d %d %d\n", oldv[0], oldv[1], oldv[2], oldv[3], oldv[4], newv[0], newv[1],
           newv[2], newv[3], newv[4]);
}
extern "C" __declspec(dllexport) void __cdecl B200History_Cheat(int slot, const wchar_t *what, const wchar_t *detail) {
    printf("LOG Cheat slot %d what ", slot);
    Utf8(what);
    printf(" detail ");
    Utf8(detail);
    printf("\n");
}
extern "C" __declspec(dllexport) void __cdecl B200History_AppearanceChanged(int slot, int oldHead, int oldBody,
                                                                           int newHead, int newBody, int oldSex,
                                                                           int newSex, const char *how) {
    printf("LOG Appearance slot %d head %d->%d body %d->%d sex %d->%d how %s\n", slot, oldHead, newHead, oldBody,
           newBody, oldSex, newSex, how ? how : "");
}
extern "C" __declspec(dllexport) void __cdecl B200History_Purchase(int what, const char *item, const char *event,
                                                                  int eventKind, const char *detail, int price,
                                                                  int givenBack, const char *how) {
    printf("LOG Purchase %s item %s event %s kind %d detail %s price %d back %d how %s\n",
           what == 0 ? "cancelled" : what == 1 ? "refused" : what == 2 ? "refunded" : "?", item ? item : "",
           event ? event : "", eventKind, detail ? detail : "", price, givenBack, how ? how : "");
}
extern "C" __declspec(dllexport) int __cdecl B200History_LogName(const char *stored, char *out, int cap) {
    int n = 0;
    while (stored[n] && n + 1 < cap) { out[n] = stored[n]; ++n; }
    out[n] = 0;
    return n;
}

// ---- the Head Look stand-in: "headlook <0|1|2>" the look kept, "headlook none" not loaded, "headlook fail" the
// file cannot be written.
static int HeadLookNow = 0;
static bool HeadLookHere = true, HeadLookFails = false;
extern "C" __declspec(dllexport) int __cdecl B200HeadLook_Get(int slot) {
    return HeadLookHere && slot == 0 ? HeadLookNow : -1;
}
extern "C" __declspec(dllexport) int __cdecl B200HeadLook_Set(int slot, int look) {
    printf("HEADLOOK slot %d look %d%s\n", slot, look, HeadLookFails ? " refused" : "");
    if (HeadLookFails) return 0;
    HeadLookNow = look;
    return 1;
}

// ---- Time Controls' stand-in (vf2time_b200.dll): "timeskip <price> <result>"
static int SkipPrice = -2, SkipResult = 0;
extern "C" __declspec(dllexport) int __cdecl B200Time_TimeSkipPrice() { return SkipPrice; }
extern "C" __declspec(dllexport) int __cdecl B200Time_ChooseTimeSkip(HWND owner) {
    printf("TIMESKIP owner %d result %d\n", owner ? 1 : 0, SkipResult);
    return SkipResult;
}

// ---- Change Sex's stand-in (Change sex... makes the change at once): the other sex; "gender fail" its file cannot be
// written (nothing changed)
static bool GenderFails = false;
extern "C" __declspec(dllexport) int __cdecl B200Gender_ChangeSex(int slot) {
    printf("GENDER change slot %d%s\n", slot, GenderFails ? " refused" : "");
    if (GenderFails) return 0;
    *F(slot, LOOKS_VILLAGER_GENDER) = 1 - *F(slot, LOOKS_VILLAGER_GENDER);
    return 1;
}

// ---- Original Looks' stand-in: "orig <sex> <head> <body>" the original kept for slot 0; none by default
static int OrigSex = -1, OrigHead = -1, OrigBody = -1;
extern "C" __declspec(dllexport) int __cdecl B200OrigLook_Get(int slot, int *sex, int *head, int *body) {
    if (slot != 0 || OrigSex < 0) return 0;
    *sex = OrigSex;
    *head = OrigHead;
    *body = OrigBody;
    return 1;
}

// ---- the store's price multiplier stand-in: "prices <percent> <free>"
static int PricePercent = 100;
static int __cdecl Multiplier(int price) { return (int)(((long long)price * PricePercent + 50) / 100); }

typedef void (__cdecl *SetupFn)(unsigned char *, unsigned char *, void *, void *);
typedef void (__cdecl *PricesFn)(void *, int);
typedef int (__cdecl *PriceFn)(int);
typedef int (__cdecl *BuyFn)(int, int);
typedef int (__cdecl *ChooserFn)(int, const char *);
typedef int (__cdecl *NewAgeFn)(int, int);
typedef const wchar_t *(__cdecl *SkipLabelFn)();
typedef int (__cdecl *SkipFn)();
typedef int (__cdecl *AppearanceFn)(int);

static unsigned Field(const char *name) {
    static const struct { const char *name; unsigned off; } kFields[] = {
        { "age", UP_VILLAGER_AGE }, { "lived", UP_VILLAGER_STATE + UP_STATE_LIVED },
        { "health", UP_VILLAGER_STATE + UP_STATE_HEALTH },
        { "career", UP_VILLAGER_CAREER }, { "pregnant", UP_VILLAGER_STATE + UP_STATE_PREGNANT },
        { "like0", UP_VILLAGER_LIKES }, { "like1", UP_VILLAGER_LIKES + 4 }, { "like2", UP_VILLAGER_LIKES + 8 },
        { "dislike0", UP_VILLAGER_DISLIKES }, { "dislike1", UP_VILLAGER_DISLIKES + 4 },
        { "dislike2", UP_VILLAGER_DISLIKES + 8 }, { "head", LOOKS_VILLAGER_HEAD }, { "body", LOOKS_VILLAGER_BODY },
        { "sex", LOOKS_VILLAGER_GENDER },
    };
    for (unsigned i = 0; i < sizeof(kFields) / sizeof(kFields[0]); ++i)
        if (!strcmp(name, kFields[i].name)) return kFields[i].off;
    return 0;
}

static void Dump(int slot) {
    printf("DUMP slot %d age %d likes %d %d %d dislikes %d %d %d head %d body %d sex %d money %.0f spends %u lived %d pregnant %d\n", slot,
           *F(slot, UP_VILLAGER_AGE), *F(slot, UP_VILLAGER_LIKES), *F(slot, UP_VILLAGER_LIKES + 4),
           *F(slot, UP_VILLAGER_LIKES + 8), *F(slot, UP_VILLAGER_DISLIKES), *F(slot, UP_VILLAGER_DISLIKES + 4),
           *F(slot, UP_VILLAGER_DISLIKES + 8), *F(slot, LOOKS_VILLAGER_HEAD), *F(slot, LOOKS_VILLAGER_BODY),
           *F(slot, LOOKS_VILLAGER_GENDER), Money[0], Spends,
           *F(slot, UP_VILLAGER_STATE + UP_STATE_LIVED), *F(slot, UP_VILLAGER_STATE + UP_STATE_PREGNANT));
}

// The store's own Set Age to 18 row as the executable has it (its pinned run, for villager `slot`), first as it is or
// with its write replaced by the DLL; then whether every register and the flags came back.
static bool StoreAge18(HMODULE dll, int slot, bool replaced) {
    typedef int (__cdecl *RowFn)(unsigned char *);
    RowFn row = (RowFn)GetProcAddress(dll, "B200Upgrades_TestSetAgeRow");
    unsigned char *code = (unsigned char *)VirtualAlloc(0, 4096, MEM_COMMIT, PAGE_EXECUTE_READWRITE);
    if (!row || !code) return false;
    const unsigned n = sizeof(kUpBytes_set_age_18);
    memcpy(code, kUpBytes_set_age_18, n);
    *(unsigned *)(code + 7) = (unsigned)(size_t)Villagers;         // add eax, the villagers; its je goes nowhere
    code[n] = 0xC3;
    DWORD was;
    VirtualProtect(code, 4096, PAGE_EXECUTE_READ, &was);
    if (replaced && !row(code)) return false;
    unsigned got[6], flags[2];
    __asm {
        push ebx
        push esi
        push edi
        mov eax, slot
        mov ecx, 11h
        mov edx, 22h
        mov ebx, 33h
        mov esi, 44h
        mov edi, 55h
        call code
        pushfd
        pop dword ptr [flags]
        mov dword ptr [got], eax
        mov dword ptr [got + 4], ecx
        mov dword ptr [got + 8], edx
        mov dword ptr [got + 12], ebx
        mov dword ptr [got + 16], esi
        mov dword ptr [got + 20], edi
        mov eax, slot
        imul eax, eax, LOOKS_VILLAGER_STRIDE
        add eax, Villagers
        pushfd
        pop dword ptr [flags + 4]
        pop edi
        pop esi
        pop ebx
    }
    printf("KEPT %d\n", got[0] == (unsigned)(size_t)V(slot) && got[1] == 0x11 && got[2] == 0x22 && got[3] == 0x33
           && got[4] == 0x44 && got[5] == 0x55 && flags[0] == flags[1] ? 1 : 0);
    return true;
}

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    Answers = argv[1];
    Villagers = (unsigned char *)calloc(LOOKS_HOUSEHOLD_SLOTS, LOOKS_VILLAGER_STRIDE);
    if (!Villagers) return 3;
    for (int s = 0; s < (int)LOOKS_HOUSEHOLD_SLOTS; ++s) {
        *F(s, UP_VILLAGER_CAREER) = -1;
        for (int i = 0; i < 3; ++i) { *F(s, UP_VILLAGER_LIKES + 4 * i) = -1; *F(s, UP_VILLAGER_DISLIKES + 4 * i) = -1; }
    }
    V(0)[LOOKS_VILLAGER_ACTIVE] = 1;
    memcpy(V(0) + LOOKS_VILLAGER_NAME, "Ann", 4);
    *F(0, UP_VILLAGER_AGE) = 700;
    *F(0, UP_VILLAGER_STATE + UP_STATE_HEALTH) = 100;
    *F(0, UP_VILLAGER_STATE + UP_STATE_HAPPINESS) = 80;
    *F(0, UP_VILLAGER_STATE + UP_STATE_ENERGY) = 70;
    *F(0, UP_VILLAGER_STATE + UP_STATE_HUNGER) = 40;
    *F(0, LOOKS_VILLAGER_HEAD) = 3;
    *F(0, LOOKS_VILLAGER_BODY) = 4;

    char path[MAX_PATH];
    DWORD n = GetModuleFileNameA(0, path, MAX_PATH);
    while (n && path[n - 1] != '\\') --n;
    path[n] = 0;
    strcat_s(path, "vf2upgrades_test.dll");
    HMODULE dll = LoadLibraryA(path);
    if (!dll) { printf("NO DLL\n"); return 4; }
    SetupFn setup = (SetupFn)GetProcAddress(dll, "B200Upgrades_TestSetup");
    BuyFn buy = (BuyFn)GetProcAddress(dll, "B200Upgrades_TestBuy");
    ChooserFn chooser = (ChooserFn)GetProcAddress(dll, "B200Upgrades_TestChooser");
    NewAgeFn newAge = (NewAgeFn)GetProcAddress(dll, "B200Upgrades_TestNewAge");
    PricesFn prices = (PricesFn)GetProcAddress(dll, "B200Upgrades_TestPrices");
    PriceFn price = (PriceFn)GetProcAddress(dll, "B200Upgrades_TestPrice");
    SkipLabelFn skipLabel = (SkipLabelFn)GetProcAddress(dll, "B200Upgrades_TestTimeSkipLabel");
    SkipFn skip = (SkipFn)GetProcAddress(dll, "B200Upgrades_TestTimeSkip");
    AppearanceFn appearance = (AppearanceFn)GetProcAddress(dll, "B200Upgrades_TestAppearanceBuy");
    if (!setup || !buy || !chooser || !newAge || !prices || !price || !skipLabel || !skip || !appearance) {
        printf("NO EXPORTS\n");
        return 5;
    }
    setup(Villagers, (unsigned char *)Money, (void *)&Spend, (void *)&TestBox);

    for (int i = 2; i < argc; ++i) {
        const char *c = argv[i];
        if (!strcmp(c, "set") && i + 3 < argc) {
            int slot = atoi(argv[i + 1]);
            if (!strcmp(argv[i + 2], "active")) V(slot)[LOOKS_VILLAGER_ACTIVE] = (unsigned char)atoi(argv[i + 3]);
            else *F(slot, Field(argv[i + 2])) = atoi(argv[i + 3]);
            i += 3;
        } else if (!strcmp(c, "money") && i + 1 < argc) {
            Money[0] = atof(argv[++i]);
        } else if (!strcmp(c, "buy") && i + 2 < argc) {
            int r = buy(atoi(argv[i + 1]), atoi(argv[i + 2]));
            printf("RESULT %d\n", r);
            i += 2;
        } else if (!strcmp(c, "chooser") && i + 2 < argc) {
            int r = chooser(atoi(argv[i + 1]), argv[i + 2]);
            printf("RESULT %d\n", r);
            i += 2;
        } else if (!strcmp(c, "newage") && i + 2 < argc) {
            printf("AGE %d\n", newAge(atoi(argv[i + 1]), atoi(argv[i + 2])));
            i += 2;
        } else if (!strcmp(c, "prices") && i + 2 < argc) {
            PricePercent = atoi(argv[i + 1]);
            prices((void *)&Multiplier, atoi(argv[i + 2]));
            i += 2;
        } else if (!strcmp(c, "noprices") && i + 1 < argc) {      // no generated price code: no multiplier
            prices(0, atoi(argv[++i]));
        } else if (!strcmp(c, "price") && i + 1 < argc) {
            printf("PRICE %d\n", price(atoi(argv[++i])));
        } else if (!strcmp(c, "headlook") && i + 1 < argc) {
            const char *a = argv[++i];
            if (!strcmp(a, "none")) HeadLookHere = false;
            else if (!strcmp(a, "fail")) HeadLookFails = true;
            else HeadLookNow = atoi(a);
        } else if (!strcmp(c, "timeskip") && i + 2 < argc) {
            SkipPrice = atoi(argv[i + 1]);
            SkipResult = atoi(argv[i + 2]);
            i += 2;
        } else if (!strcmp(c, "skiplabel")) {
            printf("LABEL ");
            Utf8(skipLabel());
            printf("\n");
        } else if (!strcmp(c, "skip")) {
            printf("RESULT %d\n", skip());
        } else if (!strcmp(c, "appearance") && i + 1 < argc) {
            printf("RESULT %d\n", appearance(atoi(argv[++i])));
        } else if ((!strcmp(c, "store18") || !strcmp(c, "store18raw")) && i + 1 < argc) {
            if (!StoreAge18(dll, atoi(argv[++i]), !strcmp(c, "store18"))) { printf("NO ROW\n"); return 7; }
        } else if (!strcmp(c, "gender") && i + 1 < argc) {
            GenderFails = !strcmp(argv[++i], "fail");
        } else if (!strcmp(c, "orig") && i + 3 < argc) {
            OrigSex = atoi(argv[i + 1]);
            OrigHead = atoi(argv[i + 2]);
            OrigBody = atoi(argv[i + 3]);
            i += 3;
        } else if (!strcmp(c, "dump") && i + 1 < argc) {
            Dump(atoi(argv[++i]));
        } else {
            printf("BAD %s\n", c);
            return 6;
        }
    }
    return 0;
}
