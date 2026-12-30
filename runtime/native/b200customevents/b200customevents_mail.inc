// b200customevents_mail.inc -- included by b200customevents.cpp: a player's e-mail events (Kind: email).
//
// The executable knows a bought Custom Event only as a popup it plays once the store is closed
// (B200CustomEvents_CustomPlay). So an e-mail event is carried here:
//   bought     B200CustomEvents_ChooseFor keeps it in mail.dat as BOUGHT (not kept: nothing is queued, the executable
//              gives the money back);
//   delivered  B200CustomEvents_CustomPlay makes the record MAILED and puts a letter of the game's own e-mail events
//              (type 1) on the family's computer (theGameState::QueueEmailMessage). Nothing shows yet;
//   opened     a family member is dropped on the computer: the executable asks B200CustomEvents_Natural(1), which takes
//              the oldest MAILED record out of mail.dat and plays the event in the game's e-mail look.
// The executable gives a BOUGHT record's money back; from MAILED on this DLL does (CeMailRefund). One that cannot be
// played any more is given back once, never both ways.
//
// The game does not save its letters, and the executable's own waiting picks use up the same letter: so once a second,
// while a MAILED record of this family waits and no letter of the type is there, it is put back (CeMailTick, a timer of
// the game's own thread: the game's SDL event loop dispatches it).
//
// mail.dat (little-endian): "VF2WMAIL", u32 version 1, u32 count, `count` records of CeMail, and the FNV-1a 64 of all
// before it. Written whole as mail.tmp, then moved over the old one; removed when no record is left. One that is
// damaged is set aside as mail.b1 (.b2 ...), never written over. A record is a family's: the save's number and the
// family's name, as the executable keeps its own waiting picks.

#include "b200events_sites.h"

extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_CustomCheck(int index);

enum { CE_MAIL_BOUGHT = 1, CE_MAIL_MAILED = 2 };
enum { CE_MAIL_VERSION = 1, CE_MAIL_ROOM = 256, CE_MAIL_PER_FAMILY = 32 };
struct CeMail {
    int state;                  // CE_MAIL_BOUGHT, CE_MAIL_MAILED
    int slot;                   // theGameState's save number
    char family[32];            // the save's family name, as the save holds it
    int check;                  // the event's fingerprint (CeFingerprint)
    int paid;                   // given back when it cannot happen
    int whoSlot;                // the editor's "Family member in the picture:", -1 Random
    unsigned short who[64];     // and the name they had
};
static_assert(sizeof(CeMail) == 180, "mail.dat");
static const char kCeMailMagic[8] = { 'V', 'F', '2', 'W', 'M', 'A', 'I', 'L' };

static CeMail gCeMail[CE_MAIL_ROOM];
static int gCeMailCount;
static int gCeMailSlot = -1;            // the family the file was last read for
static char gCeMailFamily[32];
static bool gCeMailRead;                // read for that family
static bool gCeMailHeld;                // it is there but was not read: it is never written over
static bool gCeMailBusy;                // a letter is being opened (CeMailTick waits)
static bool gCeMailNew;                 // the last purchase was an e-mail event (until B200CustomEvents_Said)
#ifdef B200CUSTOMEVENTS_TEST
static int gTestMailSaveFails;          // the harness makes the next saves fail
static unsigned char *gTestGameState;   // the harness's game state, and its two functions
static bool (*gTestMailWaiting)(int type);
static void (*gTestQueueMail)(int type);
static TIMERPROC gTestMailTick;
static const unsigned char *gTestExe;   // or an executable laid out in memory, for EvFind
#endif

// ---- the executable's places (runtime/b200_events_sites.py)
static unsigned gEvAt[EV_PIN_COUNT];
enum { EV_GROUP_MAIL, EV_GROUP_ANSWERS, EV_GROUP_STRING, EV_GROUP_HEALTH, EV_GROUPS };
static int gEvFound[EV_GROUPS];         // the e-mail's, the answers', the words', SetHealth: 0 not looked for yet, 1 every one found, -1 not

static bool EvFindGroup(int group) {
    if (gEvFound[group]) return gEvFound[group] > 0;
    gEvFound[group] = -1;
    const unsigned char *exe = (const unsigned char *)GetModuleHandleW(0);
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestExe) exe = gTestExe;
#endif
    if (!exe) return false;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(exe + ((const IMAGE_DOS_HEADER *)exe)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    static const int first[EV_GROUPS + 1] = { 0, EV_MAIL_PIN_COUNT, EV_GET_STRING, EV_SET_HEALTH, EV_PIN_COUNT };
    for (int p = first[group]; p < first[group + 1]; ++p) {
        const LnPin pin = { EV_PINS[p].name, EV_PINS[p].len, EV_PINS[p].bytes, EV_PINS[p].mask };
        unsigned hits = 0;
        for (unsigned k = 0; k < nt->FileHeader.NumberOfSections && hits < 2; ++k) {
            if (!(s[k].Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
            unsigned h = 0, len = s[k].Misc.VirtualSize ? s[k].Misc.VirtualSize : s[k].SizeOfRawData;
            unsigned at = MeScan(exe + s[k].VirtualAddress, len, pin, &h);
            if (h && !hits) gEvAt[p] = at;
            hits += h;
        }
        if (hits != 1) return false;
    }
    for (unsigned c = 0; !group && c < sizeof(EV_CALLS) / sizeof(EV_CALLS[0]); ++c) {
        const unsigned at = gEvAt[EV_CALLS[c].pin] + EV_CALLS[c].offset;
        if (at + 5 + *(const unsigned *)(size_t)(at + 1) != gEvAt[EV_CALLS[c].target]) return false;
    }
    if (!group) {
        const unsigned field = *(const unsigned *)(size_t)(gEvAt[EV_GAME_STATE] + EV_GAME_STATE_FIELD);
        if (field - (unsigned)(size_t)exe >= nt->OptionalHeader.SizeOfImage - 4) return false;
    }
    gEvFound[group] = 1;
    return true;
}
static bool EvFind() { return EvFindGroup(0); }      // the e-mail's

// The game state (0: none yet, or the places were not found).
static unsigned char *CeGameState() {
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestGameState) return gTestGameState;
#endif
    if (!EvFind()) return 0;
    return **(unsigned char ***)(size_t)(gEvAt[EV_GAME_STATE] + EV_GAME_STATE_FIELD);
}

// An e-mail event can be carried: the executable plays bought events later (host version 3) and the places are found.
static bool CeMailReady() {
    if (!gHost || gHost->version < 3) return false;
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestQueueMail) return true;
#endif
    return EvFind();
}

// A letter of the game's e-mail events on the computer, unless one waits already.
static void CeQueueLetter(unsigned char *state) {
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestQueueMail) {
        if (!gTestMailWaiting(EV_MAIL_EVENT)) gTestQueueMail(EV_MAIL_EVENT);
        return;
    }
#endif
    if (!EvFind()) return;
    typedef bool (__fastcall *WaitingFn)(void *self, void *edx, int type);
    typedef void (__fastcall *QueueFn)(void *self, void *edx, int type);
    if (!((WaitingFn)(size_t)gEvAt[EV_MAIL_WAITING])(state, 0, EV_MAIL_EVENT))
        ((QueueFn)(size_t)gEvAt[EV_QUEUE_MAIL])(state, 0, EV_MAIL_EVENT);
}

// ---- the file
static unsigned long long CeMailHash(const unsigned char *p, size_t n) {
    unsigned long long h = 14695981039346656037ull;
    for (size_t i = 0; i < n; ++i) { h ^= p[i]; h *= 1099511628211ull; }
    return h;
}

// The Family History's purchase record: `what` 1 refused, 2 refunded (vf2history_b200.dll, when it is loaded).
#ifdef B200CUSTOMEVENTS_TEST
static void (*gTestPurchase)(int what, const char *event, int price, int givenBack, const char *how);
#endif
static void CeMailLog(int what, const wchar_t *title, int paid, int givenBack, const char *how) {
    char event[512] = "";
    if (title && !WideCharToMultiByte(CP_UTF8, 0, title, -1, event, (int)sizeof(event), 0, 0)) event[0] = 0;
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestPurchase) { gTestPurchase(what, event, paid, givenBack, how); return; }
#endif
    typedef void (__cdecl *PurchaseFn)(int, const char *, const char *, int, const char *, int, int, const char *);
    HMODULE history = GetModuleHandleW(L"vf2history_b200.dll");
    PurchaseFn LogPurchase = history ? (PurchaseFn)GetProcAddress(history, "B200History_Purchase") : 0;
    if (LogPurchase) LogPurchase(what, "Custom Events", event, 1, 0, paid, givenBack, how);
}

// This save's number and its family's name. False with no game.
static bool CeMailKey(int *slot, char *family) {
    const unsigned char *state = CeGameState();
    if (!state || !MeHasFamilyName()) return false;
    *slot = *(const int *)(state + EV_SAVE_SLOT);
    const char *name = gHost->familyName();
    int i = 0;
    for (; name && name[i] && i < 31; ++i) family[i] = name[i];
    for (; i < 32; ++i) family[i] = 0;
    return true;
}

static bool CeMailMine(const CeMail &m) {
    return m.slot == gCeMailSlot && memcmp(m.family, gCeMailFamily, sizeof(m.family)) == 0;
}

// mail.dat's bytes into gCeMail: 1 read, 0 not a whole file of ours, -1 a newer version's.
static int CeMailParse(const unsigned char *data, size_t size) {
    gCeMailCount = 0;
    if (size < 24 || memcmp(data, kCeMailMagic, 8) != 0) return 0;
    unsigned version, count;
    memcpy(&version, data + 8, 4);
    memcpy(&count, data + 12, 4);
    unsigned long long hash;
    memcpy(&hash, data + size - 8, 8);
    if (hash != CeMailHash(data, size - 8)) return 0;
    if (version > CE_MAIL_VERSION) return -1;
    if (version != CE_MAIL_VERSION || count > CE_MAIL_ROOM || size != 24 + count * sizeof(CeMail)) return 0;
    memcpy(gCeMail, data + 16, count * sizeof(CeMail));
    for (unsigned k = 0; k < count; ++k) {
        CeMail &m = gCeMail[k];
        if ((m.state != CE_MAIL_BOUGHT && m.state != CE_MAIL_MAILED) || !m.check || m.paid < 0 || m.family[31]
            || m.who[63] || m.whoSlot < -1)
            return 0;
    }
    gCeMailCount = (int)count;
    return 1;
}

// `name` beside the e-mails' file (`plain`, as CeDataPath gave it): its temporary and its set-aside copies.
static bool CeMailBeside(const wchar_t *plain, const wchar_t *name, wchar_t *out) {
    const wchar_t *last = wcsrchr(plain, L'\\');
    if (!last || (size_t)(last + 1 - plain) + wcslen(name) >= CE_PATH_ROOM) return false;
    wcsncpy_s(out, CE_PATH_ROOM, plain, (size_t)(last + 1 - plain));
    wcscat_s(out, CE_PATH_ROOM, name);
    return true;
}

static void CeMailRead() {
    gCeMailCount = 0;
    gCeMailHeld = true;                 // until it is known to be read, or not there
    wchar_t plain[CE_PATH_ROOM], path[CE_PATH_ROOM];
    if (!CeDataPath(plain, L"mail.dat", false) || !CeLongName(plain, path)) return;
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
    if (f == INVALID_HANDLE_VALUE) {
        const DWORD why = GetLastError();
        gCeMailHeld = why != ERROR_FILE_NOT_FOUND && why != ERROR_PATH_NOT_FOUND;
        return;
    }
    static unsigned char data[24 + CE_MAIL_ROOM * sizeof(CeMail) + 1];   // one more: a longer file is not ours
    DWORD got = 0;
    const bool read = ReadFile(f, data, sizeof(data), &got, 0) != 0;
    CloseHandle(f);
    if (!read) return;
    const int is = CeMailParse(data, got);
    if (is != 0) { gCeMailHeld = is < 0; return; }
    for (int k = 1; k <= 99; ++k) {     // damaged: set aside, never written over
        wchar_t plainAside[CE_PATH_ROOM], aside[CE_PATH_ROOM], name[16];
        _snwprintf_s(name, 16, _TRUNCATE, L"mail.b%d", k);
        if (!CeMailBeside(plain, name, plainAside) || !CeLongName(plainAside, aside)) return;
        if (MoveFileExW(path, aside, 0)) {
            gCeMailHeld = false;
            CeMailLog(1, 0, 0, 0, "The file of waiting e-mail events could not be read, so it was set aside.");
            return;
        }
        const DWORD why = GetLastError();
        if (why != ERROR_ALREADY_EXISTS && why != ERROR_FILE_EXISTS) return;
    }
}

// The records of the family now played, read again when another one is (or when the file could not be read before and
// `again`). False with no game, or when the file is there and cannot be read.
static bool CeMailSync(bool again) {
    int slot;
    char family[32];
    if (!CeMailKey(&slot, family)) return false;
    if (!gCeMailRead || slot != gCeMailSlot || memcmp(family, gCeMailFamily, sizeof(family)) != 0
        || (again && gCeMailHeld)) {
        gCeMailSlot = slot;
        memcpy(gCeMailFamily, family, sizeof(family));
        gCeMailRead = true;
        CeMailRead();
    }
    return !gCeMailHeld;
}

static bool CeMailSave() {
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestMailSaveFails) { --gTestMailSaveFails; return false; }
#endif
    wchar_t plain[CE_PATH_ROOM], plainTemp[CE_PATH_ROOM], path[CE_PATH_ROOM], temp[CE_PATH_ROOM];
    if (gCeMailHeld || !CeDataPath(plain, L"mail.dat", true) || !CeMailBeside(plain, L"mail.tmp", plainTemp)
        || !CeLongName(plain, path) || !CeLongName(plainTemp, temp))
        return false;
    if (!gCeMailCount) {
        if (DeleteFileW(path)) return true;
        const DWORD why = GetLastError();
        return why == ERROR_FILE_NOT_FOUND || why == ERROR_PATH_NOT_FOUND;
    }
    static unsigned char data[24 + CE_MAIL_ROOM * sizeof(CeMail)];
    const unsigned version = CE_MAIL_VERSION, count = (unsigned)gCeMailCount;
    const size_t used = 16 + count * sizeof(CeMail);
    memcpy(data, kCeMailMagic, 8);
    memcpy(data + 8, &version, 4);
    memcpy(data + 12, &count, 4);
    memcpy(data + 16, gCeMail, count * sizeof(CeMail));
    const unsigned long long hash = CeMailHash(data, used);
    memcpy(data + used, &hash, 8);
    HANDLE f = CreateFileW(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (f == INVALID_HANDLE_VALUE) return false;
    DWORD wrote = 0;
    const bool ok = WriteFile(f, data, (DWORD)(used + 8), &wrote, 0) && wrote == used + 8 && FlushFileBuffers(f);
    CloseHandle(f);
    if (ok && MoveFileExW(temp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) return true;
    DeleteFileW(temp);
    return false;
}

// This family's oldest record in that state, of that event (check 0: of any), or -1.
static int CeMailFind(int state, int check) {
    for (int k = 0; k < gCeMailCount; ++k)
        if (gCeMail[k].state == state && (!check || gCeMail[k].check == check) && CeMailMine(gCeMail[k])) return k;
    return -1;
}

static int CeMailWaiting() {
    int n = 0;
    for (int k = 0; k < gCeMailCount; ++k) n += CeMailMine(gCeMail[k]) ? 1 : 0;
    return n;
}

static void CeMailRemove(int k) {
    for (; k + 1 < gCeMailCount; ++k) gCeMail[k] = gCeMail[k + 1];
    --gCeMailCount;
}

// Record `k` out of the list and the file. False, and still there as it was, when the file could not be written.
static bool CeMailTake(int k, CeMail &taken) {
    taken = gCeMail[k];
    CeMailRemove(k);
    if (CeMailSave()) return true;
    for (int i = gCeMailCount; i > k; --i) gCeMail[i] = gCeMail[i - 1];
    gCeMail[k] = taken;
    ++gCeMailCount;
    return false;
}

// ---- bought
// Why an e-mail event cannot be queued now, said in a box over `owner` before anything is asked; true when it can.
static bool CeMailCan(HWND owner) {
    if (!CeMailReady()) {
        CeRefuse(owner, TRW(L"E-mail events are not available with this game file, so no event was queued. Choose Popup "
                            L"instead."));
        return false;
    }
    if (!CeMailSync(true)) {
        CeRefuse(owner, TRW(L"The file of waiting e-mail events (mail.dat) could not be read, so no event was queued. "
                            L"Choose Popup instead."));
        return false;
    }
    if (CeMailWaiting() >= CE_MAIL_PER_FAMILY || gCeMailCount >= CE_MAIL_ROOM) {
        CeRefuse(owner, TRW(L"32 bought e-mails are already waiting on the computer, so no more can be queued now. Read "
                            L"one first, or choose Popup."));
        return false;
    }
    return true;
}

// The e-mail event just chosen, kept with its price and its family member (CeKeepWho's entry moves here).
static bool CeMailBuy(int index, int paid) {
    const CeEvent &e = gCustomEvents[index];
    CeMail m;
    memset(&m, 0, sizeof(m));
    m.whoSlot = -1;
    if (gCeWhoNew) {
        m.whoSlot = gCeWhoNew->slot;
        wcsncpy_s((wchar_t *)m.who, 64, gCeWhoNew->name, _TRUNCATE);
        gCeWhoNew->check = 0;
        gCeWhoNew = 0;
    }
    if (!CeMailReady() || !CeMailSync(true) || gCeMailCount >= CE_MAIL_ROOM) return false;
    m.state = CE_MAIL_BOUGHT;
    m.slot = gCeMailSlot;
    memcpy(m.family, gCeMailFamily, sizeof(m.family));
    m.check = CeFingerprint(e.title, e.pageCount > 0 ? e.pages[0].text : L"");
    m.paid = paid > 0 ? paid : 0;
    gCeMail[gCeMailCount++] = m;
    if (CeMailSave()) return gCeMailNew = true;
    --gCeMailCount;
    return false;
}

// The purchase ended without being queued: the record just kept goes (the executable gives the money back).
static void CeMailUnbuy() {
    if (!gCeMailNew) return;
    gCeMailNew = false;
    for (int k = gCeMailCount - 1; k >= 0; --k)
        if (gCeMail[k].state == CE_MAIL_BOUGHT && CeMailMine(gCeMail[k])) {
            CeMail gone;
            if (!CeMailTake(k, gone)) CeMailRemove(k);      // the file keeps it: never mailed, so never given back twice
            return;
        }
}

// ---- delivered: 1 its letter is on the computer, 0 it could not be kept (the executable gives the money back), -1 no
// e-mail event of this fingerprint was bought.
static int CeMailPost(int check) {
    if (!CeMailSync(true)) return -1;
    const int k = CeMailFind(CE_MAIL_BOUGHT, check);
    if (k < 0) return -1;
    gCeMail[k].state = CE_MAIL_MAILED;
    if (!CeMailReady() || !CeMailSave()) {
        CeMailRemove(k);
        CeMailSave();                   // when this fails too the file keeps it as BOUGHT, which is never opened
        return 0;
    }
    CeQueueLetter(CeGameState());
    return 1;
}

// The event of that fingerprint is gone from the files: a bought one's record goes with it.
static void CeMailGone(int check) {
    if (!gCeMailRead && !CeMailReady()) return;
    if (!CeMailSync(false)) return;
    const int k = CeMailFind(CE_MAIL_BOUGHT, check);
    CeMail gone;
    if (k >= 0) CeMailTake(k, gone);
}

// ---- opened
// The first page's words with the letter's head: "From: <sender>", "To: The <family> Family", an empty line. A new
// string the caller frees.
static wchar_t *CeMailText(const CeEvent &ev, const wchar_t *text) {
    wchar_t family[64], to[160];
    family[0] = 0;
    const char *stored = MeHasFamilyName() ? gHost->familyName() : 0;
    int n = 0;
    while (stored && n < 20 && stored[n]) ++n;
    if (n) MeStoredText(stored, n, family, 64);
    if (family[0]) _snwprintf_s(to, 160, _TRUNCATE, TRW(L"To: The %s Family"), family);
    else wcsncpy_s(to, 160, TRW(L"To: Your Family"), _TRUNCATE);
    const wchar_t *from = ev.from && ev.from[0] ? ev.from : TRW(L"Your Neighbors"), *word = TRW(L"From:");
    const size_t cap = wcslen(word) + wcslen(from) + wcslen(to) + wcslen(text) + 8;
    wchar_t *out = (wchar_t *)malloc(cap * sizeof(wchar_t));
    if (out) _snwprintf_s(out, cap, _TRUNCATE, L"%s %s\n%s\n\n%s", word, from, to, text);
    return out;
}

// The event of that fingerprint as the files are now: an e-mail event first (a popup may have the same title and first
// page), or -1.
static int CeMailEvent(int check) {
    LoadCustomEvents();
    int other = -1;
    for (int i = 0; i < gCustomEventCount; ++i) {
        if (B200CustomEvents_CustomCheck(i) != check) continue;
        if (CeIsEmail(gCustomEvents[i])) return i;
        if (other < 0) other = i;
    }
    return other;
}

static void CeMailRefund(const CeMail &m, const wchar_t *title) {
    if (m.paid > 0) gHost->effect(CE_MONEY, m.paid, -1);
    CeMailLog(2, title, m.paid, m.paid, "It could not happen when its e-mail was opened.");
    wchar_t text[400], dollars[24];
    CeDollars(m.paid, dollars, 24);
    if (m.paid > 0)
        _snwprintf_s(text, 400, _TRUNCATE, TRW(L"Your e-mail event could not happen, so it was not played. Your %s was "
                                               L"given back."), dollars);
    else
        wcsncpy_s(text, 400, TRW(L"Your e-mail event could not happen, so it was not played. Nothing was charged."),
                  _TRUNCATE);
    LeaveFullscreen windowed;
    CeMessageTitled(GetActiveWindow(), text, TRW(L"Custom Event"), MB_OK | MB_ICONINFORMATION);
}

// A letter of the game's e-mail events was opened: this family's oldest waiting e-mail event. False when none waits.
static bool CeMailOpen() {
    if (gCeMailBusy || !CeMailReady() || !CeMailSync(true)) return false;
    const int k = CeMailFind(CE_MAIL_MAILED, 0);
    if (k < 0) return false;
    gCeMailBusy = true;
    CeMail m;
    if (CeMailTake(k, m)) {             // first out of the file, so a paid event never plays twice
        const int index = CeMailEvent(m.check);
        bool happened = false;
        if (index >= 0 && !(CeEventFilters(gCustomEvents[index]) & gContentFilters)) {
            wchar_t who[64];
            wcsncpy_s(who, 64, (const wchar_t *)m.who, _TRUNCATE);
            happened = PlayCustomEventFor(index, CeStillHome(m.whoSlot, who), true);
        }
        if (!happened) CeMailRefund(m, index >= 0 ? gCustomEvents[index].title : 0);
    }                                   // not taken: it waits, and its letter comes again (CeMailTick)
    gCeMailBusy = false;
    return true;
}

// ---- the timer
static unsigned gCeMailThread, gCeMailTicks;   // which thread started the timer, and its ticks
static bool gCeMailTimer;
static void CeMailLetters() {
    int slots[30];
    if (gCeMailBusy || !CeMailReady() || !CeMailSync(false) || CeMailFind(CE_MAIL_MAILED, 0) < 0) return;
    if (gHost->people(slots, 30) > 0) CeQueueLetter(CeGameState());
}
static void CALLBACK CeMailTick(HWND, UINT, UINT_PTR, DWORD) {
    if (GetCurrentThreadId() != gCeMailThread) return;
    ++gCeMailTicks;
    CeMailLetters();
}
static void CeMailStart() {
    if (!CeMailReady() || gCeMailTimer) return;
    gCeMailThread = GetCurrentThreadId();
#ifndef B200CUSTOMEVENTS_TEST
    gCeMailTimer = SetTimer(0, 0, 1000, CeMailTick) != 0;
#else
    gTestMailTick = CeMailTick;          // the harness calls it: its windows would let it come at any time
#endif
}
