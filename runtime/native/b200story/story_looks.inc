// story_looks.inc -- the Story / Cheat Upgrades page's Looks area (included by b200story.cpp): "Change sex...",
// "Gender presentation: use the other sex's look" and "Reset to original" for the family member picked in the list.
// This page only asks; the companion DLLs do (the Virtual Villagers patcher's Change Appearance words, 2026-11-15):
//   vf2gender_b200.dll   "Change Sex and Gender Presentation" (runtime/native/b200gender)
//   vf2origlook_b200.dll "Original Looks" (runtime/native/b200origlook)
// Each is loaded here, at startup, from beside this DLL while its own switch says so (vf2gender.ini [Patches]
// ChangeSexAndGender=1, vf2origlook.ini [Patches] OriginalLooks=1; the patcher writes each with its row), as the
// Family History DLL loads Family Statistics: no executable byte of their own. A control whose DLL is not loaded (its
// row off) is greyed out, as a Story button whose row is not listed.

enum { ID_ST_SEXNOW = 830, ID_ST_CHANGESEX, ID_ST_PRESENT, ID_ST_RESET };

static const wchar_t kGenderDll[] = L"vf2gender_b200.dll";
static const wchar_t kOrigLookDll[] = L"vf2origlook_b200.dll";

// An export of a loaded companion, or 0 (the module looked up by name: never loaded here).
static void *GetModuleHandleProc(const wchar_t *dll, const char *name) {
    HMODULE m = GetModuleHandleW(dll);
    return m ? (void *)GetProcAddress(m, name) : 0;
}

// <this DLL's folder>\<file>
static bool BesideStory(const wchar_t *file, wchar_t *out, int cap) {
    DWORD n = GetModuleFileNameW(gModule, out, (DWORD)cap);
    if (n == 0 || n >= (DWORD)cap) return false;
    while (n > 0 && out[n - 1] != L'\\' && out[n - 1] != L'/') --n;
    int f = (int)wcslen(file);
    if (n == 0 || (int)n + f + 1 > cap) return false;
    wcscpy_s(out + n, (size_t)(cap - (int)n), file);
    return true;
}

// Original Looks (origlook) or Change Sex and Gender Presentation: its DLL, while its switch says so.
static void LoadLooksCompanion(bool origlook) {
    wchar_t path[MAX_PATH];
    if (!BesideStory(origlook ? L"vf2origlook.ini" : L"vf2gender.ini", path, MAX_PATH)) return;
    if (GetPrivateProfileIntW(L"Patches", origlook ? L"OriginalLooks" : L"ChangeSexAndGender", 0, path) != 1) return;
    if (!BesideStory(origlook ? kOrigLookDll : kGenderDll, path, MAX_PATH)) return;
    HMODULE m = LoadLibraryW(path);
    typedef int (__cdecl *StartupFn)();
    StartupFn start = m ? (StartupFn)GetProcAddress(m, origlook ? "B200OrigLook_Startup" : "B200Gender_Startup") : 0;
    if (start) start();
}

static void LoadLooksCompanions() {
    LoadLooksCompanion(true);
    LoadLooksCompanion(false);
}

typedef int (__cdecl *LooksSlotFn)(int);
typedef int (__cdecl *LooksSlot2Fn)(int, int);
typedef int (__cdecl *LooksLookFn)(int, int *, int *, int *);

// The person's sex, head and body now, from whichever of the two DLLs is loaded.
static bool LooksNow(int slot, int *sex, int *head, int *body) {
    LooksLookFn now = (LooksLookFn)GetModuleHandleProc(kGenderDll, "B200Gender_Now");
    if (!now) now = (LooksLookFn)GetModuleHandleProc(kOrigLookDll, "B200OrigLook_Now");
    return now && now(slot, sex, head, body) == 1;
}

static const wchar_t *SexWordCap(int sex) { return sex == 1 ? TRW(L"Female") : TRW(L"Male"); }
static const wchar_t *SexWordLower(int sex) { return sex == 1 ? TRW(L"female") : TRW(L"male"); }

static void ShowLooks(HWND dlg) {
    int who = StorySelected(dlg);
    bool gender = GetModuleHandleProc(kGenderDll, "B200Gender_ChangeSex") != 0;
    bool orig = GetModuleHandleProc(kOrigLookDll, "B200OrigLook_Reset") != 0;
    int sex = 0, head = 0, body = 0;
    bool known = who >= 0 && LooksNow(who, &sex, &head, &body);
    wchar_t line[64];
    const wchar_t *args[2] = { TRW(L"Sex:"), known ? SexWordCap(sex) : L"" };
    FormatW(line, 64, L"%s %s", args, 2);
    SetDlgItemTextW(dlg, ID_ST_SEXNOW, line);
    EnableWindow(GetDlgItem(dlg, ID_ST_CHANGESEX), known && gender);
    LooksSlotFn presentation = (LooksSlotFn)GetModuleHandleProc(kGenderDll, "B200Gender_Presentation");
    bool on = known && presentation && presentation(who) == 1;
    CheckDlgButton(dlg, ID_ST_PRESENT, on ? BST_CHECKED : BST_UNCHECKED);
    EnableWindow(GetDlgItem(dlg, ID_ST_PRESENT), known && gender);
    EnableWindow(GetDlgItem(dlg, ID_ST_RESET), known && orig);
}

static void LooksRefused(HWND dlg, const wchar_t *title) {
    MessageBoxW(dlg, TRW(L"The look could not be kept: the patcher's file for this save could not be written. "
                         L"Nothing was changed."), title, MB_OK | MB_ICONWARNING);
}

static bool LooksAsk(HWND dlg, const wchar_t *text, const wchar_t *title) {
    return MessageBoxW(dlg, text, title, MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2) == IDYES;
}

// The Change sex warning's paragraphs from the third on (the pregnancy, babies, at once, what stays, what follows).
static void SexParagraphs(wchar_t *out, int cap, const wchar_t *name, bool pregnant) {
    wchar_t part[1200];
    out[0] = 0;
    const wchar_t *one[1] = { name };
    const wchar_t *two[2] = { name, name };
    if (pregnant) {
        FormatW(part, 1200, TRW(L"%s is pregnant. %s stays pregnant, and the baby is born as before."), two, 2);
        wcscat_s(out, (size_t)cap, part);
        wcscat_s(out, (size_t)cap, L"\n\n");
    }
    wcscat_s(out, (size_t)cap, TRW(L"Babies follow the game's own rule, which reads the sex it keeps: the game gives a "
                                   L"couple a baby only when one of them is female and the other male. Nothing else "
                                   L"changes with the sex."));
    wcscat_s(out, (size_t)cap, L"\n\n");
    wcscat_s(out, (size_t)cap, TRW(L"It is done at once. Press Change sex again to change it back."));
    wcscat_s(out, (size_t)cap, L"\n\n");
    FormatW(part, 1200, TRW(L"These stay as they are: the name, the head and body numbers, the skills, the career, the "
                            L"marriage and every parent record. Children keep %s as the parent recorded at their "
                            L"birth."), one, 1);
    wcscat_s(out, (size_t)cap, part);
    wcscat_s(out, (size_t)cap, L"\n\n");
    FormatW(part, 1200, TRW(L"The patcher's own records follow %s: the Family Tree, the logs, the skin tone and the "
                            L"original look."), one, 1);
    wcscat_s(out, (size_t)cap, part);
}

static void ChangeSexClicked(HWND dlg) {
    int who = StorySelected(dlg);
    LooksSlotFn change = (LooksSlotFn)GetModuleHandleProc(kGenderDll, "B200Gender_ChangeSex");
    int sex = 0, head = 0, body = 0;
    if (who < 0 || !change || !LooksNow(who, &sex, &head, &body)) return;
    wchar_t name[64], text[6000], part[1200];
    PersonName(who, name, 64);
    const wchar_t *to = SexWordLower(sex == 1 ? 0 : 1);
    const wchar_t *first[2] = { name, to };
    FormatW(text, 6000, TRW(L"Change %s's sex to %s?"), first, 2);
    wcscat_s(text, 6000, L"\n\n");
    const wchar_t *second[3] = { name, name, to };
    FormatW(part, 1200, TRW(L"This changes the sex the game keeps for %s. The game then draws %s with the %s "
                            L"hairstyles and outfits (the same head and body numbers)."), second, 3);
    wcscat_s(text, 6000, part);
    wcscat_s(text, 6000, L"\n\n");
    wchar_t rest[4000];
    SexParagraphs(rest, 4000, name, gHost->value(who, STORY_FIELD_PREGNANT) != 0);
    wcscat_s(text, 6000, rest);
    if (!LooksAsk(dlg, text, TRW(L"Change sex")) || !StoryPresent(who)) return;
    int done = change(who);
    if (done == 0) LooksRefused(dlg, TRW(L"Change sex"));
    ShowLooks(dlg);
}

static void PresentationClicked(HWND dlg) {
    int who = StorySelected(dlg);
    LooksSlot2Fn set = (LooksSlot2Fn)GetModuleHandleProc(kGenderDll, "B200Gender_SetPresentation");
    if (who < 0 || !set) return;
    int on = IsDlgButtonChecked(dlg, ID_ST_PRESENT) == BST_CHECKED ? 1 : 0;
    if (set(who, on) == 0) LooksRefused(dlg, TRW(L"Gender presentation"));
    ShowLooks(dlg);
}

static void ResetClicked(HWND dlg) {
    int who = StorySelected(dlg);
    LooksLookFn get = (LooksLookFn)GetModuleHandleProc(kOrigLookDll, "B200OrigLook_Get");
    LooksSlotFn reset = (LooksSlotFn)GetModuleHandleProc(kOrigLookDll, "B200OrigLook_Reset");
    int sex = 0, head = 0, body = 0, osex = 0, ohead = 0, obody = 0;
    if (who < 0 || !get || !reset || !LooksNow(who, &sex, &head, &body)) return;
    if (get(who, &osex, &ohead, &obody) != 1) {
        MessageBoxW(dlg, TRW(L"No original look is kept for them yet."), TRW(L"Reset to original"),
                    MB_OK | MB_ICONINFORMATION);
        return;
    }
    bool sexChanges = osex != sex && (osex == 0 || osex == 1) && GetModuleHandleProc(kGenderDll, "B200Gender_ResetSex") != 0;
    bool skin = GetModuleHandleProc(L"vf2skin_b200.dll", "VvfpSkinToneResetToBirth") != 0;
    wchar_t name[64], h[16], b[16], text[6000], part[1200];
    PersonName(who, name, 64);
    PutNumber(h, ohead, false);
    PutNumber(b, obody, false);
    const wchar_t *first[1] = { name };
    FormatW(text, 6000, TRW(L"Reset %s to their original look?"), first, 1);
    wcscat_s(text, 6000, L"\n\n");
    if (sexChanges) {
        const wchar_t *args[4] = { h, b, SexWordLower(osex), name };
        FormatW(part, 1200, skin ? TRW(L"Head %s, body %s, and sex %s -- the look %s had when the patcher first saw "
                                       L"them. Gender presentation is turned off, and the skin tone goes back to the "
                                       L"birth tone.")
                                 : TRW(L"Head %s, body %s, and sex %s -- the look %s had when the patcher first saw "
                                       L"them. Gender presentation is turned off."), args, 4);
    } else {
        const wchar_t *args[3] = { h, b, name };
        FormatW(part, 1200, skin ? TRW(L"Head %s, body %s -- the look %s had when the patcher first saw them. Gender "
                                       L"presentation is turned off, and the skin tone goes back to the birth tone.")
                                 : TRW(L"Head %s, body %s -- the look %s had when the patcher first saw them. Gender "
                                       L"presentation is turned off."), args, 3);
    }
    wcscat_s(text, 6000, part);
    if (sexChanges) {
        wchar_t rest[4000];
        SexParagraphs(rest, 4000, name, gHost->value(who, STORY_FIELD_PREGNANT) != 0);
        wcscat_s(text, 6000, L"\n\n");
        wcscat_s(text, 6000, rest);
    }
    if (!LooksAsk(dlg, text, TRW(L"Reset to original")) || !StoryPresent(who)) return;
    int done = reset(who);
    if (done == 0) LooksRefused(dlg, TRW(L"Reset to original"));
    else if (done == -1)
        MessageBoxW(dlg, TRW(L"No original look is kept for them yet."), TRW(L"Reset to original"),
                    MB_OK | MB_ICONINFORMATION);
    ShowLooks(dlg);
}

// The Looks area's controls, below the values (y = its top).
static void LooksTemplate(Template &t, int y) {
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP;
    t.Item(BUTTON, BS_GROUPBOX, 6, y, 288, 66, -1, TRW(L"Looks of the family member picked above"));
    t.Item(STATIC, SS_LEFT, 14, y + 16, 130, 12, ID_ST_SEXNOW, L"");
    t.Item(BUTTON, push, 150, y + 13, 132, 16, ID_ST_CHANGESEX, TRW(L"Change sex..."));
    t.Item(BUTTON, BS_AUTOCHECKBOX | WS_TABSTOP, 14, y + 32, 268, 12, ID_ST_PRESENT,
           TRW(L"Gender presentation: use the other sex's look"));
    t.Item(BUTTON, push, 14, y + 46, 132, 16, ID_ST_RESET, TRW(L"Reset to original"));
}

// The Looks area's clicks: true when `id` was one of its controls.
static bool LooksCommand(HWND dlg, int id) {
    if (id == ID_ST_CHANGESEX) ChangeSexClicked(dlg);
    else if (id == ID_ST_PRESENT) PresentationClicked(dlg);
    else if (id == ID_ST_RESET) ResetClicked(dlg);
    else return false;
    return true;
}
