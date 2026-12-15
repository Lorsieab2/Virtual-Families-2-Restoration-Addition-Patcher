// owned_upgrades.inc -- Story / Cheat Upgrades' "Owned Upgrades..." window. Included by b200story.cpp.
//
// The owner (2026-12-03, both Virtual Families patchers): "i want an option to enable and disable anti-spam in the
// game and any other upgrades". One tick box for every one-time upgrade the family can own: ticked = owned. The
// boxes open showing what the family owns now; Apply asks first (Yes / No, No the default), then has the executable
// change each one the store's own way. Turning one on here is free. Each one turned off is asked about on its own (the
// owner, Q50): "Remove X? It is not refunded, and you can buy it again later.", and once the game removed it, "X was
// removed. No refund was issued." The ones turned on share one question listing them.
//
// This DLL has no game address: the executable's VF2StoryHost (version 2, work/patch_mobile_furniture_pack.py) reads
// and changes each upgrade by its store row's item id:
//   * owned(item): 1 owned, 0 not, -1 a row this executable does not have (the row is hidden here);
//   * setOwned(item, on): the four Special Upgrades rows through their own purchase (VF2ApplyVisibleSpecialUpgrade;
//     the Brokerage Account bought until it is owned, removed to 1%), the Maid, the Gardener, the ten Home
//     Renovations and the Anti-spam Software / Rockhound Certificate removed through the store's own buy-again removal
//     (VF2RemoveOwnedUpgrade) and given as the game gives them (VF2StoryTakeUpgrade: TakeOne and the game's own
//     load-time state, so no builders come); then the game saves. It answers whether the item is owned afterwards.
// An executable older than host version 2 has no such calls: the page's button is greyed out.
// The Anti-spam Software and the Rockhound Certificate are shown only while Free and Guaranteed Cheats is on (the
// host's setting STORY_SETTING_FREE_CHEATS), as the Special Upgrades page lists their Ownership rows only then.
// Left out: the career upgrades (0xEB..0x109; the game has no way to remove one), the mobile renovation styles and the
// second bathroom's remodels (a look chosen, not something owned), and the services and consumables.

#ifndef TRN
#define TRN(text) text   // a text kept in a table: the translations template reads TRN as it reads TRW
#endif

enum { ID_ST_OWNED = 835 };   // the Story / Cheat Upgrades page's button that opens this window (830-833: the Looks area)
enum { ID_OU_FIRST = 840, ID_OU_APPLY = 870, ID_OU_NOTE };

struct OwnedRow {
    int item;                  // the store row's item id
    const wchar_t *name;       // the store's name for it
};

static const OwnedRow kOwnedRows[] = {
    { 0xE1, TRN(L"Deck Expansion") }, { 0xE2, TRN(L"West Auxiliary Room") }, { 0xE3, TRN(L"West Room Renovation") },
    { 0xE4, TRN(L"Bedroom 1") }, { 0xE5, TRN(L"Bedroom 2") }, { 0xE6, TRN(L"2nd Bathroom") },
    { 0xE7, TRN(L"Small Central Room") }, { 0xE8, TRN(L"Large Central Room") }, { 0xE9, TRN(L"Large North Room") },
    { 0xEA, TRN(L"Rear Deck Expansion") },
    { 0x158, TRN(L"Anti-spam Software") }, { 0x159, TRN(L"Rockhound Certificate") },
    { 0x115, TRN(L"On Call Maid Service") }, { 0x116, TRN(L"On Call Gardening Service") },
    { 0x117, TRN(L"Brokerage Account") }, { 0x118, TRN(L"Food Club") }, { 0x119, TRN(L"Health Plan") },
    { 0x11A, TRN(L"Lucky Rock") },
};
static const int kOwnedCount = (int)(sizeof kOwnedRows / sizeof kOwnedRows[0]);
static const int kOwnedRenovations = 10;
static const int kOwnedBrokerageItem = 0x117;

// The executable has the Owned Upgrades calls (host version 2). A version 1 host's struct ends before them.
static bool OwnedAvailable() { return gHost && gHost->version >= 2; }

// Whether the row for `item` is in the window: the executable has it (state >= 0), and the two ownership cheats
// (Anti-spam Software, Rockhound Certificate) only with Free and Guaranteed Cheats. A row not shown is never asked
// about or changed.
static bool OwnedRowShown(int item, int state, bool freeCheats) {
    if (state < 0) return false;
    if (item == 0x158 || item == 0x159) return freeCheats;
    return true;
}

// ---------------------------------------------------------------- the question (pure: the tests run it)
static void OwnedAppend(wchar_t *out, int cap, const wchar_t *text) {
    int n = (int)wcslen(out);
    while (*text && n < cap - 1) out[n++] = *text++;
    out[n] = 0;
}

// What cannot be fully undone by turning row i back, under its question; nothing for most rows.
static void OwnedNote(wchar_t *out, int cap, int i) {
    if (kOwnedRows[i].item != kOwnedBrokerageItem) return;
    OwnedAppend(out, cap, L"\n\n");
    OwnedAppend(out, cap, TRW(L"Not fully undone by turning it back:"));
    OwnedAppend(out, cap, L"\n    ");
    OwnedAppend(out, cap, TRW(L"Brokerage Account: each purchase adds 2% to the bank's interest rate, at most 11%, "
                              L"and it counts as owned above 10%. Turning it on buys it as often as that takes; "
                              L"turning it off drops the rate to 1%, not back to what it was."));
}

// The Yes / No question for the upgrades turned on: every one, then what cannot be fully undone among them.
static void OwnedQuestion(wchar_t *out, int cap, const bool *want, const int *have, const bool *shown) {
    out[0] = 0;
    OwnedAppend(out, cap, TRW(L"Change the upgrades your family owns?"));
    OwnedAppend(out, cap, L"\n\n");
    OwnedAppend(out, cap, TRW(L"Turn on (free):"));
    for (int i = 0; i < kOwnedCount; ++i) {
        if (!shown[i] || have[i] != 0 || !want[i]) continue;
        OwnedAppend(out, cap, L"\n    ");
        OwnedAppend(out, cap, TRW(kOwnedRows[i].name));
    }
    for (int i = 0; i < kOwnedCount; ++i)
        if (shown[i] && have[i] == 0 && want[i]) OwnedNote(out, cap, i);
    OwnedAppend(out, cap, L"\n\n");
    OwnedAppend(out, cap, TRW(L"Yes changes them now. No changes nothing."));
}

// The Yes / No question for row i turned off (the owner, Q50), its name as the window shows it; its note under it.
static void OwnedRemoveQuestion(wchar_t *out, int cap, int i) {
    const wchar_t *args[1] = { TRW(kOwnedRows[i].name) };
    FormatW(out, cap, TRW(L"Remove %s? It is not refunded, and you can buy it again later."), args, 1);
    OwnedNote(out, cap, i);
}

static int OwnedAskBox(HWND owner, const wchar_t *text) {
    return MessageBoxW(owner, text, TRW(L"Owned Upgrades"), MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2);
}

// Apply: nothing is changed unless the player answers Yes. Each upgrade turned off first, one question each, and
// after the game removed it, its result; then one question for those turned on. Answers the number of upgrades changed.
static int OwnedApply(HWND dlg, const bool *want, const bool *shown, int (*ask)(HWND, const wchar_t *)) {
    int have[sizeof kOwnedRows / sizeof kOwnedRows[0]];
    bool any = false, anyOn = false;
    for (int i = 0; i < kOwnedCount; ++i) {
        have[i] = shown[i] ? gHost->owned(kOwnedRows[i].item) : -1;
        if (shown[i] && have[i] >= 0 && want[i] != (have[i] == 1)) any = true;
        if (shown[i] && have[i] == 0 && want[i]) anyOn = true;
    }
    if (!any) { Message(dlg, TRW(L"Nothing to change: every box already shows what your family owns.")); return 0; }
    static wchar_t text[8192];
    int changed = 0;
    static wchar_t failed[2048];
    failed[0] = 0;
    for (int i = 0; i < kOwnedCount; ++i) {
        if (!shown[i] || have[i] != 1 || want[i]) continue;
        OwnedRemoveQuestion(text, 8192, i);
        if (ask(dlg, text) != IDYES) continue;
        int now = gHost->setOwned(kOwnedRows[i].item, 0);
        if (now == 0) {
            ++changed;
            const wchar_t *args[1] = { TRW(kOwnedRows[i].name) };
            FormatW(text, 8192, TRW(L"%s was removed. No refund was issued."), args, 1);
            Message(dlg, text);
        } else {
            OwnedAppend(failed, 2048, L"\n    ");
            OwnedAppend(failed, 2048, TRW(kOwnedRows[i].name));
        }
    }
    if (anyOn) {
        OwnedQuestion(text, 8192, want, have, shown);
        if (ask(dlg, text) == IDYES) {
            for (int i = 0; i < kOwnedCount; ++i) {
                if (!shown[i] || have[i] != 0 || !want[i]) continue;
                if (gHost->setOwned(kOwnedRows[i].item, 1) == 1) {
                    ++changed;
                } else {
                    OwnedAppend(failed, 2048, L"\n    ");
                    OwnedAppend(failed, 2048, TRW(kOwnedRows[i].name));
                }
            }
        }
    }
    if (failed[0]) {
        wchar_t note[2400];
        const wchar_t *args[1] = { failed };
        FormatW(note, 2400, TRW(L"The game did not change these:%s"), args, 1);
        Message(dlg, note);
    }
    return changed;
}

// ---------------------------------------------------------------- the window
static bool gOwnedShown[sizeof kOwnedRows / sizeof kOwnedRows[0]];

static void OwnedShowTicks(HWND dlg) {
    for (int i = 0; i < kOwnedCount; ++i)
        CheckDlgButton(dlg, ID_OU_FIRST + i,
                       gOwnedShown[i] && gHost->owned(kOwnedRows[i].item) == 1 ? BST_CHECKED : BST_UNCHECKED);
}

static INT_PTR CALLBACK OwnedProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        bool freeCheats = gHost->setting(STORY_SETTING_FREE_CHEATS) == 1;
        for (int i = 0; i < kOwnedCount; ++i) {
            gOwnedShown[i] = OwnedRowShown(kOwnedRows[i].item, gHost->owned(kOwnedRows[i].item), freeCheats);
            SetDlgItemTextW(dlg, ID_OU_FIRST + i, TRW(kOwnedRows[i].name));
            ShowWindow(GetDlgItem(dlg, ID_OU_FIRST + i), gOwnedShown[i] ? SW_SHOW : SW_HIDE);
        }
        OwnedShowTicks(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND:
        if (HIWORD(wp) != BN_CLICKED) return TRUE;
        if (LOWORD(wp) == ID_OU_APPLY) {
            bool want[sizeof kOwnedRows / sizeof kOwnedRows[0]];
            for (int i = 0; i < kOwnedCount; ++i) want[i] = IsDlgButtonChecked(dlg, ID_OU_FIRST + i) == BST_CHECKED;
            OwnedApply(dlg, want, gOwnedShown, OwnedAskBox);
            OwnedShowTicks(dlg);                          // what the family owns now
        } else if (LOWORD(wp) == IDOK || LOWORD(wp) == IDCANCEL) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    case WM_CLOSE:
        EndDialog(dlg, 0);
        return TRUE;
    }
    return FALSE;
}

static Template &OwnedUpgradesTemplate() {
    static Template t;
    const DWORD check = BS_AUTOCHECKBOX | WS_TABSTOP;
    t.Begin(TRW(L"Owned Upgrades"), 300, 214);
    t.Item(BUTTON, BS_GROUPBOX, 6, 4, 288, 76, -1, TRW(L"Home Renovations"));
    for (int i = 0; i < kOwnedRenovations; ++i)
        t.Item(BUTTON, check, i < 5 ? 14 : 152, 18 + 12 * (i % 5), 134, 10, ID_OU_FIRST + i, L"");
    t.Item(BUTTON, BS_GROUPBOX, 6, 84, 288, 64, -1, TRW(L"Store and Special Upgrades"));
    for (int i = kOwnedRenovations; i < kOwnedCount; ++i) {
        int k = i - kOwnedRenovations;
        t.Item(BUTTON, check, k < 4 ? 14 : 152, 98 + 12 * (k % 4), 134, 10, ID_OU_FIRST + i, L"");
    }
    t.Item(STATIC, SS_LEFT, 8, 152, 284, 36, ID_OU_NOTE,
           TRW(L"Ticked means your family owns it. Apply asks first, listing every change; turning one on here is "
               L"free. Not listed: the career upgrades (the game cannot remove one) and the renovation styles."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 140, 192, 75, 16, ID_OU_APPLY, TRW(L"Apply..."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 219, 192, 75, 16, IDOK, TRW(L"Close"));
    return t;
}

static void ShowOwnedUpgrades(HWND owner) {
    if (!OwnedAvailable()) return;
    DialogBoxIndirectParamW(gModule, OwnedUpgradesTemplate().Get(), owner, OwnedProc, 0);
}
