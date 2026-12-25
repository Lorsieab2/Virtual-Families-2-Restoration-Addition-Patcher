// b200time_time.inc -- the Time Controls module; included by b200time.cpp after
// the site table (SITE), the resolver and the plan type.
//
// Adapted from the REDUX runtime-hook build's vf2fun_time.inc (Settings-screen version; a separate branch)
// for the B200 executable: every address is found in the live image by the resolver and read through
// SITE(), the Settings button is built at x = 30 / id 9, and the aging hook is a
// retargeted `call IncrementAge` instead of a 5-byte stolen run (B200 saves the
// native tick count itself, so no register juggling is needed).

// ---------------------------------------------------------------- game ABI
struct ldwPoint { int x, y; };

typedef void (__thiscall *SetSpeedFn)(void *time, int speed);
typedef void *(__cdecl *NewFn)(size_t size);
typedef void *(__cdecl *GetManagerFn)();
typedef void *(__thiscall *GetImageGridFn)(void *graphics, int image);
typedef void *(__thiscall *ButtonCtorFn)(void *self, int id, void *grid, ldwPoint pos, void *scene, bool flag);
typedef void (__thiscall *ButtonSetTextFn)(void *self, const char *text, unsigned c1, unsigned c2,
                                           unsigned c3, void *font);
typedef void (__thiscall *AddControlFn)(void *scene, void *control);
typedef int (__thiscall *ControlSizeFn)(void *control);
typedef void *(__thiscall *GetEvictFontFn)(void *strings);
typedef bool (__thiscall *HandleMessageFn)(void *scene, int message, long param);
typedef void (__thiscall *OptionsDrawFn)(void *dialog);
typedef bool (__thiscall *OptionsMouseFn)(void *dialog, int a, int b, int c);
typedef void (__thiscall *IncrementAgeFn)(int *age, int ticks);
typedef bool (__thiscall *GameStateSlotFn)(void *state, int slot);
typedef int (__thiscall *CalcPriceFn)(void *storeScene, int item, bool *sale);
typedef void (__thiscall *MoneySpendFn)(void *money, float amount, bool flag);

// Resolved from the live module base by ResolveAbi() before anything is planned.
static SetSpeedFn SetSpeed;
static void *GameTime;
static NewFn GameNew;
static GetManagerFn GraphicsGet;
static GetImageGridFn GetImageGrid;
static GetEvictFontFn GetEvictFont;
static ButtonCtorFn ButtonCtor;
static ButtonSetTextFn ButtonSetText;
static AddControlFn AddControl;
static HandleMessageFn NativeOptionsHandleMessage;
static OptionsDrawFn NativeOptionsDraw;
static OptionsMouseFn NativeOptionsMouse;
static IncrementAgeFn NativeIncrementAge;
static GameStateSlotFn NativeGameStateSave;
static GameStateSlotFn NativeGameStateLoad;
static unsigned NativeSetChecked;       // read by the naked constructor stub
static unsigned char **GameStatePtr;
static unsigned VillagerBase;           // first villager's age field: manager + array + age offset
static CalcPriceFn CalcPrice;
static MoneySpendFn MoneySpend;
static double *Money;                   // CMoney's balance (its first field)

static void ResolveAbi() {
    SetSpeed = (SetSpeedFn)SITE(SET_SPEED);
    GameTime = (void *)SITE(GAME_TIME);
    GameNew = (NewFn)SITE(GAME_NEW);
    GraphicsGet = (GetManagerFn)SITE(GRAPHICS_GET);
    GetImageGrid = (GetImageGridFn)SITE(GRAPHICS_GET_IMAGE_GRID);
    GetEvictFont = (GetEvictFontFn)SITE(GET_EVICT_FONT);
    ButtonCtor = (ButtonCtorFn)SITE(BUTTON_CTOR);
    ButtonSetText = (ButtonSetTextFn)SITE(BUTTON_SET_TEXT);
    AddControl = (AddControlFn)SITE(SCENE_ADD_CONTROL);
    NativeOptionsHandleMessage = (HandleMessageFn)SITE(OPTIONS_HANDLE_MESSAGE);
    NativeOptionsDraw = (OptionsDrawFn)SITE(OPTIONS_DRAW);
    NativeOptionsMouse = (OptionsMouseFn)SITE(OPTIONS_MOUSE);
    NativeIncrementAge = (IncrementAgeFn)SITE(INCREMENT_AGE);
    NativeGameStateSave = (GameStateSlotFn)SITE(GAME_STATE_SAVE);
    NativeGameStateLoad = (GameStateSlotFn)SITE(GAME_STATE_LOAD);
    NativeSetChecked = SITE(CONTROL_SET_CHECKED);
    GameStatePtr = (unsigned char **)SITE(GAME_STATE_INSTANCE_PTR);
    VillagerBase = SITE(VILLAGER_MANAGER) + B200TC_VILLAGER_ARRAY_OFFSET + B200TC_VILLAGER_AGE_OFFSET;
    CalcPrice = (CalcPriceFn)SITE(CALC_PRICE);
    MoneySpend = (MoneySpendFn)SITE(MONEY_SPEND);
    Money = (double *)SITE(MONEY);
}

static const int kTimeButtonId = B200TC_TIME_BUTTON_ID;

// ---------------------------------------------------------------- Translations
// Every text the button and the dialog show is asked of the Translations DLL (vf2tr_b200.dll, loaded after this one,
// so it is looked up when the text is drawn) by its English; with no translation, or without that DLL, the English
// itself comes back. TRW (a wide text) and TRA (a narrow text with its room in bytes) mark the texts: the Translations
// window's template lists each of them (tools/gen_vf2_patch_strings.py reads these markers, and
// tests/test_vf2_translation_strings.py fails on a visible text that is not marked). A text with %s places is a
// printf format: FormatW fills it.
typedef const wchar_t *(__cdecl *TrTextWFn)(const wchar_t *);
typedef const char *(__cdecl *TrTextAFn)(const char *, int);
static const wchar_t *TrTextW(const wchar_t *english) {
    HMODULE module = GetModuleHandleW(L"vf2tr_b200.dll");
    TrTextWFn fn = module ? (TrTextWFn)GetProcAddress(module, "B200Tr_TextW") : 0;
    const wchar_t *shown = fn ? fn(english) : english;
    return shown ? shown : english;
}
static const char *TrTextA(const char *english, int room) {
    HMODULE module = GetModuleHandleW(L"vf2tr_b200.dll");
    TrTextAFn fn = module ? (TrTextAFn)GetProcAddress(module, "B200Tr_TextA") : 0;
    const char *shown = fn ? fn(english, room) : english;
    return shown ? shown : english;
}
#define TRW(text) TrTextW(text)
#define TRA(text, room) TrTextA(text, room)

// "%s" takes the next argument, "%%" is a percent sign; the result is cut to cap - 1 characters.
static void FormatW(wchar_t *out, int cap, const wchar_t *format, const wchar_t *first, const wchar_t *second) {
    int n = 0, taken = 0;
    for (const wchar_t *f = format; *f && n < cap - 1; ++f) {
        if (f[0] == L'%' && f[1] == L'%') {
            out[n++] = L'%';
            ++f;
        } else if (f[0] == L'%' && f[1] == L's') {
            const wchar_t *s = taken++ == 0 ? first : second;
            ++f;
            while (s && *s && n < cap - 1) out[n++] = *s++;
        } else {
            out[n++] = *f;
        }
    }
    out[n] = 0;
}

static unsigned char *VillagerByIndex(int index) {
    if (index < 0 || index >= 30) return 0;
    return (unsigned char *)(SITE(VILLAGER_MANAGER) + B200TC_VILLAGER_ARRAY_OFFSET +
                             (unsigned)index * B200TC_VILLAGER_STRIDE);
}

// ---------------------------------------------------------------- pause and speed
// theGameState keeps the speed in one int (+0x25B18). 20 is slow, 10 normal,
// 5 fast (2x), 2 is 5x, 1 is 10x. The Space key pauses by SetSpeed(999) and adding 999 to
// the field, and resumes by SetSpeed(field - 999) and storing that, so the
// speed to come back to rides along as the part below 999. These do the same.
static int *SpeedField() {
    unsigned char *state = *GameStatePtr;
    return state ? (int *)(state + B200TC_GAME_STATE_SPEED_FIELD) : 0;
}

static bool GamePaused() {
    int *field = SpeedField();
    return field && *field >= (int)B200TC_PAUSED_OFFSET;
}

// The speed the game runs at when not paused.
static int UnderlyingSpeed() {
    int *field = SpeedField();
    if (!field) return B200TC_SPEED_NORMAL;
    int speed = *field >= (int)B200TC_PAUSED_OFFSET ? *field - (int)B200TC_PAUSED_OFFSET : *field;
    return speed > 0 ? speed : B200TC_SPEED_NORMAL;
}

static void PauseGame() {
    int *field = SpeedField();
    if (!field || *field >= (int)B200TC_PAUSED_OFFSET) return;
    SetSpeed(GameTime, B200TC_PAUSED_OFFSET);
    *field += B200TC_PAUSED_OFFSET;
}

// Stock Space does SetSpeed(10) when the field is exactly 999; the speed is
// normal then, as in the Options dialog.
static void ResumeGame() {
    int *field = SpeedField();
    if (!field || *field < (int)B200TC_PAUSED_OFFSET) return;
    int speed = *field - (int)B200TC_PAUSED_OFFSET;
    if (speed <= 0) speed = B200TC_SPEED_NORMAL;
    SetSpeed(GameTime, speed);
    *field = speed;
}

static void ChooseSpeed(int speed) {
    int *field = SpeedField();
    if (!field) return;
    if (*field >= (int)B200TC_PAUSED_OFFSET) {
        *field = (int)B200TC_PAUSED_OFFSET + speed;  // stays paused; Resume restores this speed
        return;
    }
    SetSpeed(GameTime, speed);
    *field = speed;
}

// ---------------------------------------------------------------- time warp
static int WarpTicks;        // ticks each pending villager still gets
static unsigned WarpPending; // bit i: villager i has not yet been given them

static bool Eligible(int index) {
    const unsigned char *v = VillagerByIndex(index);
    return v && v[B200TC_VILLAGER_ACTIVE_OFFSET] && !v[B200TC_VILLAGER_LEFT_HOME_OFFSET] &&
           *(const int *)(v + B200TC_VILLAGER_HEALTH_OFFSET) > 0;
}

// Everyone at home and alive now gets `ticks` extra age ticks.
static void StartTimeWarp(int ticks) {
    WarpPending = 0;
    for (int i = 0; i < 30; ++i)
        if (Eligible(i)) WarpPending |= 1u << i;
    WarpTicks = WarpPending ? ticks : 0;
}

// True while someone is still waiting for the ticks. A villager who died or
// left home since cannot receive them (the game skips those), so is dropped.
static bool WarpUnderWay() {
    for (int i = 0; i < 30; ++i)
        if ((WarpPending & (1u << i)) && !Eligible(i)) WarpPending &= ~(1u << i);
    if (!WarpPending) WarpTicks = 0;
    return WarpPending != 0;
}

// The ticks IncrementAge is given for the villager whose age field is `age`.
static int WarpTicksFor(const int *age, int ticks) {
    if (!WarpTicks) return ticks;
    unsigned offset = (unsigned)age - VillagerBase;
    if (offset % B200TC_VILLAGER_STRIDE != 0 || offset / B200TC_VILLAGER_STRIDE >= 30) return ticks;
    unsigned bit = 1u << (offset / B200TC_VILLAGER_STRIDE);
    if (!(WarpPending & bit)) return ticks;
    WarpPending &= ~bit;
    int warp = WarpTicks;
    if (!WarpPending) WarpTicks = 0;
    return ticks + warp;
}

// Choose Time Skip Amount (below): queues its next step once the last one has been given; drops a skip.
static void TimeSkipStep();
static void TimeSkipDrop();
// Its file beside the slot's save (it survives a quit): written at every save, read back at a load.
static void SkipSaved(void *state, int slot);
static void SkipLoaded(void *state, int slot);
static void SkipDroppedAtLoad();   // an unpaid skip a load drops: its record waits for the next aging call

// Replaces the call to CVillagerBio::IncrementAge(int) inside
// AllVillagersTimeflowUpkeep (thiscall: ecx = &age, one stack argument, ret 4).
// __fastcall with a dummy EDX has the same ABI. The game keeps the NATIVE tick
// count in [ebp-14h] for the accumulator remainder, so only the age is affected.
static void __fastcall IncrementAgeWithWarp(int *age, void *, int ticks) {
    TimeSkipStep();
    NativeIncrementAge(age, WarpTicksFor(age, ticks));
}

// ---------------------------------------------------------------- the Time Warp's price
// Owner decision 2026-11-01: the button costs what the store's own Time Warp costs, read from the game
// at the click, and paid the way a store purchase pays (the store's money call with the negated price).
// With the patcher's Free and Guaranteed Cheats ticked it stays free.
// The price is CScrollingStoreScene::CalcPrice's, the number the store shows and charges: GetPrice's
// price, then (in every patched executable) VF2ApplyPriceMultiplier, the price cheats and 0.1-10x Prices
// (the Difficulty Sliders; the owner, 2026-11-29: the sliders stack with the cheats). Before, the button
// read GetPrice alone and so charged the base price while the store showed the multiplied one.

// Free and Guaranteed Cheats: the running executable's own 1-byte ".vf2free" section holds 1. No such
// section (every build up to B205), an empty one, or any other byte: not free.
static bool FreeAndGuaranteedCheats() {
    const unsigned char *exe = (const unsigned char *)GetModuleHandleW(0);
    if (!exe) return false;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(exe + ((const IMAGE_DOS_HEADER *)exe)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    static const char kName[IMAGE_SIZEOF_SHORT_NAME] = { '.', 'v', 'f', '2', 'f', 'r', 'e', 'e' };
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        unsigned k = 0;
        while (k < IMAGE_SIZEOF_SHORT_NAME && s[i].Name[k] == (BYTE)kName[k]) ++k;
        if (k != IMAGE_SIZEOF_SHORT_NAME) continue;
        unsigned size = s[i].Misc.VirtualSize ? s[i].Misc.VirtualSize : s[i].SizeOfRawData;
        return size >= 1 && exe[s[i].VirtualAddress] == 1;
    }
    return false;
}

// CalcPrice reads one field of its store scene: +0D4h, the store's category (3 = the sale items, at half
// price). The Settings window is not the store, so it asks with a scene whose fields are all 0 (an
// ordinary category), as large as the field it reads; the sale flag it can write is not asked for.
static unsigned char NoStoreScene[B200TC_CALC_PRICE_SCENE_BYTES];

// The store's price of its Time Warp now (-1 if the game does not know the item).
static int TimeWarpPrice() {
    return CalcPrice(NoStoreScene, B200TC_TIME_WARP_ITEM, 0);
}

// Whole dollars of the balance (the game shows money rounded down; the balance never goes below 0).
static unsigned Dollars() {
    double balance = *Money;
    if (!(balance > 0)) return 0;
    if (balance >= 2147483647.0) return 2147483647u;
    return (unsigned)(int)balance;
}

// ---------------------------------------------------------------- save and load
// theGameState::Save / Load (int slot), thiscall, ret 4, bool. Slot 0 is the
// player header only (+0x25B20, not the speed); every other slot carries the
// speed field and CGameTime's saved speed.

// The only values the stock game ever stores: normal, and normal while paused.
static bool StockSpeedValue(int field) {
    return field == (int)B200TC_SPEED_NORMAL || field == (int)(B200TC_PAUSED_OFFSET + B200TC_SPEED_NORMAL);
}

static bool __fastcall GameStateSaveSlot(void *state, void *, int slot) {
    int *field = state && slot ? (int *)((unsigned char *)state + B200TC_GAME_STATE_SPEED_FIELD) : 0;
    int live = field ? *field : (int)B200TC_SPEED_NORMAL;
    if (!field || StockSpeedValue(live)) {
        bool saved = NativeGameStateSave(state, slot);
        if (saved && slot) SkipSaved(state, slot);
        return saved;
    }
    bool paused = live >= (int)B200TC_PAUSED_OFFSET;
    // CGameTime saves its own speed too: rebase it to normal (the game's own
    // SetSpeed, as a speed change does) so the save is a normal-speed save.
    bool running = !paused && live > 0;
    if (running) SetSpeed(GameTime, B200TC_SPEED_NORMAL);
    *field = paused ? (int)(B200TC_PAUSED_OFFSET + B200TC_SPEED_NORMAL) : (int)B200TC_SPEED_NORMAL;
    bool ok = NativeGameStateSave(state, slot);
    if (running) SetSpeed(GameTime, live);
    *field = live;
    if (ok) SkipSaved(state, slot);
    return ok;
}

static bool __fastcall GameStateLoadSlot(void *state, void *, int slot) {
    bool ok = NativeGameStateLoad(state, slot);
    if (!ok || !slot || !state) return ok;
    // A different village (or the same one, later): no queued warp carries over, and no time skip either, but the
    // slot's own file (a paid skip its save holds) is read back, to go on if it is the same family. A skip bought but
    // not yet started (nothing charged, never in a file) is dropped with a record (the reviewer on #679), written at
    // the next aging call: Family History writes nothing during a load (its hook is around this one).
    SkipDroppedAtLoad();
    TimeSkipDrop();
    WarpPending = 0;
    WarpTicks = 0;
    SkipLoaded(state, slot);
    int *field = (int *)((unsigned char *)state + B200TC_GAME_STATE_SPEED_FIELD);
    if (StockSpeedValue(*field)) return ok;
    if (*field >= (int)B200TC_PAUSED_OFFSET) {
        *field = (int)(B200TC_PAUSED_OFFSET + B200TC_SPEED_NORMAL);  // stays paused; Resume runs at normal
    } else {
        *field = B200TC_SPEED_NORMAL;
        SetSpeed(GameTime, B200TC_SPEED_NORMAL);
    }
    return ok;
}

// ---------------------------------------------------------------- the dialog
// Built in memory (no resource script), like the Virtual Families 1 patcher's.
class Template {
    __declspec(align(4)) WORD buf[4096];
    int n;
    void Str(const wchar_t *s) { do buf[n++] = *s; while (*s++); }
public:
    DLGTEMPLATE *Begin(const wchar_t *title, int w, int h, int count) {
        n = 0;
        DLGTEMPLATE *t = (DLGTEMPLATE *)buf;
        t->style = DS_MODALFRAME | DS_CENTER | DS_SETFONT | WS_POPUP | WS_CAPTION | WS_SYSMENU;
        t->dwExtendedStyle = 0;
        t->cdit = (WORD)count;
        t->x = 0; t->y = 0; t->cx = (short)w; t->cy = (short)h;
        n = sizeof(DLGTEMPLATE) / 2;
        buf[n++] = 0; buf[n++] = 0;  // no menu, default class
        Str(title);
        buf[n++] = 9;                // point size
        Str(L"Segoe UI");
        return t;
    }
    void Item(WORD cls, DWORD style, int x, int y, int w, int h, int id, const wchar_t *text) {
        if (n % 2) buf[n++] = 0;  // DLGITEMTEMPLATE is DWORD aligned (n counts WORDs)
        DLGITEMTEMPLATE *it = (DLGITEMTEMPLATE *)(buf + n);
        it->style = style | WS_CHILD | WS_VISIBLE;
        it->dwExtendedStyle = 0;
        it->x = (short)x; it->y = (short)y; it->cx = (short)w; it->cy = (short)h;
        it->id = (WORD)id;
        n += sizeof(DLGITEMTEMPLATE) / 2;
        buf[n++] = 0xFFFF; buf[n++] = cls;
        Str(text);
        buf[n++] = 0;  // no creation data
    }
    DLGTEMPLATE *Get() { return (DLGTEMPLATE *)buf; }
};

enum { BUTTON = 0x80, EDIT = 0x81, STATIC = 0x82 };

// While the dialog is open the game leaves fullscreen so it cannot end up
// hidden behind the game; the exact fullscreen mode is restored afterwards.
// Uses the game's own SDL2.dll.
class LeaveFullscreen {
    typedef void *(__cdecl *GetWindowFn)();
    typedef unsigned (__cdecl *GetFlagsFn)(void *);
    typedef int (__cdecl *SetFullscreenFn)(void *, unsigned);
    void *window;
    unsigned mode;
    SetFullscreenFn setFullscreen;
public:
    LeaveFullscreen() : window(0), mode(0), setFullscreen(0) {
        HMODULE sdl = GetModuleHandleW(L"SDL2.dll");
        if (!sdl) return;
        GetWindowFn focus = (GetWindowFn)GetProcAddress(sdl, "SDL_GetKeyboardFocus");
        GetWindowFn current = (GetWindowFn)GetProcAddress(sdl, "SDL_GL_GetCurrentWindow");
        GetFlagsFn flags = (GetFlagsFn)GetProcAddress(sdl, "SDL_GetWindowFlags");
        setFullscreen = (SetFullscreenFn)GetProcAddress(sdl, "SDL_SetWindowFullscreen");
        if (!flags || !setFullscreen) return;
        void *w = focus ? focus() : 0;
        if (!w && current) w = current();
        if (!w) return;
        const unsigned SDL_WINDOW_FULLSCREEN_DESKTOP = 0x1001, SDL_WINDOW_FULLSCREEN = 0x1;
        unsigned f = flags(w);
        if (f & SDL_WINDOW_FULLSCREEN) {
            mode = f & SDL_WINDOW_FULLSCREEN_DESKTOP;
            if (setFullscreen(w, 0) == 0) window = w;
        }
    }
    ~LeaveFullscreen() {
        if (window) setFullscreen(window, mode);
    }
};

enum { ID_TC_STATUS = 560, ID_TC_PAUSE, ID_TC_RESUME, ID_TC_SLOW, ID_TC_NORMAL, ID_TC_FAST, ID_TC_X5,
       ID_TC_X10, ID_TC_WARP, ID_TC_SKIP };

static const int kWarpTicks = 3 * B200TC_TICKS_PER_YEAR;  // "+3 years"

// A tiny wide-string builder: no C runtime formatting in the dialog code (FormatW above, PutMoney below).
// "$1,234,567"
static wchar_t *PutMoney(wchar_t *p, unsigned v) {
    wchar_t digits[16];
    int n = 0;
    do { digits[n++] = (wchar_t)(L'0' + v % 10); v /= 10; } while (v);
    *p++ = L'$';
    while (n) {
        *p++ = digits[--n];
        if (n && n % 3 == 0) *p++ = L',';
    }
    return p;
}

// The Family History log's "Time Warp" record (vf2history_b200.dll, when it is loaded): who was queued, the age units
// each gets, what was paid and what made it ("Changed by:", area 1 spec 2026-12-11: "Time Warp", or "Choose Time Skip
// Amount (years X to Y of N)"). An older Family History DLL has no B200History_TimeWarpBy: its record without the line.
// Nothing when nobody was queued.
typedef void (__cdecl *HistoryTimeWarpFn)(unsigned who, int ticks, int cost, int isFree);
typedef void (__cdecl *HistoryTimeWarpByFn)(unsigned who, int ticks, int cost, int isFree, const char *changedBy);
static void LogTimeWarp(unsigned who, int ticks, int cost, bool free, const char *changedBy) {
    if (!who) return;
    HMODULE history = GetModuleHandleW(L"vf2history_b200.dll");
    if (!history) return;
    HistoryTimeWarpByFn by = (HistoryTimeWarpByFn)GetProcAddress(history, "B200History_TimeWarpBy");
    if (by) { by(who, ticks, cost, free ? 1 : 0, changedBy); return; }
    HistoryTimeWarpFn logged = (HistoryTimeWarpFn)GetProcAddress(history, "B200History_TimeWarp");
    if (logged) logged(who, ticks, cost, free ? 1 : 0);
}

// A Time Warp or Choose Time Skip Amount that was called off or refused, in the Family History log (vf2history_b200.dll's
// B200History_Purchase: 0 "Purchase cancelled", 1 "Purchase refused"; the owner's rule, everything is logged; the
// VV-to-VF porting audit, 2026-12-10, as Virtual Families 1's). Nothing was charged, so nothing is given back. English
// words (the log's), never a translation; `how` a plain sentence (a capital first letter, a full stop, no brackets:
// area 1 spec, VV's pl_reason_line). `detail` one more "Label: value" line, or 0.
enum { kPurchaseCancelled = 0, kPurchaseRefused = 1 };
#define LOG_TEXT(english) english             // a text only the log says (English), never shown
typedef void (__cdecl *HistoryPurchaseFn)(int what, const char *item, const char *event, int eventKind,
                                          const char *detail, int price, int givenBack, const char *how);
static void LogPurchase(int what, const char *item, const char *detail, int price, const char *how) {
    HMODULE history = GetModuleHandleW(L"vf2history_b200.dll");
    HistoryPurchaseFn logged = history ? (HistoryPurchaseFn)GetProcAddress(history, "B200History_Purchase") : 0;
    if (logged) logged(what, item, 0, -1, detail, price < 0 ? 0 : price, 0, how);
}

// "<words><number><tail>" in ASCII (no C runtime formatting in the dialog code).
static void LogAscii(char *out, int cap, const char *words, unsigned v, const char *tail) {
    char digits[16];
    int n = 0, at = 0;
    do { digits[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    for (const char *s = words; s && *s && at < cap - 1; ++s) out[at++] = *s;
    while (n && at < cap - 1) out[at++] = digits[--n];
    for (const char *s = tail; s && *s && at < cap - 1; ++s) out[at++] = *s;
    out[at] = 0;
}

// ---------------------------------------------------------------- Choose Time Skip Amount
// The Virtual Villagers patcher's Story / Cheat Upgrades row "Choose Time Skip Amount" (its story_time_skip.inc; the
// owner, 2026-10-10: "Choose a number of years to skip from 1-72", costing what the Time Warp costs), asked for in the
// Virtual Families games on 2026-12-07 ("from vv: pick time warp, time warp etc from tech screen upgrades"), made the
// same as VV's and Virtual Families 1's on 2026-12-11 (area 1 spec: the years box, the order of the checks, the words
// of every box, the "Time Skip" records, the row in Upgrade Me!, and the skip surviving a quit).
//
// The player types 1 to 72 years. The family lives them as a run of this window's own Time Warp (StartTimeWarp: extra
// age ticks the game's own IncrementAge adds, so birthdays, leaving home and old age happen as with the Time Warp),
// one step of at most 3 years (the Time Warp's own size) at a time. The next step is queued only after the game has
// given every family member the last one AND has run on for a while unpaused (kSkipSettleMs, measured between two of
// the game's own 2-second steps), so no step is ever bigger than the Time Warp and every step's processing is the
// game's own. The price is the Time Warp's (the store's own, read at the click; free with Free and Guaranteed
// Cheats), paid ONCE, when the first step is queued; Cancel, nobody at home, or money spent before the first step pays
// nothing.
//
// The checks come in VV's order (area 1 spec): paused (refused before anything is asked), a skip or a Time Warp already
// under way, nobody at home, then the years box, the price question (OK / Cancel), the money, and the start. As in VV
// no step is ever queued while the game is paused or one of the game's own dialogs is up (an event, an e-mail, a
// question, a store box, the Settings window, a tutorial tip) or another screen than the island is shown (the store):
// the button queues nothing, and every step, the first too, waits until all of that has been clear, with the game
// running, for kSkipSettleMs (SkipObserve looks every kSkipLookMs while a skip is under way).
//
// It is driven from the aging wrapper, which the game calls for each family member at home in its 2-second step: so it
// runs only while the game does. A paused game waits. When the last step has been given and the game has run on, a
// box "Time Skip" / "N years have passed." shows (TimeSkipNotice).
//
// It survives a quit (VV's story_queue.inc): every save of the game (theGameState::Save of a slot) writes the skip
// under way, {years asked for, years lived, years left, money charged} and who was at home, to the slot's own file in
// the Patcher Data folder (SkipFilePath: written whole to a new file, then moved over the old one), or removes the file
// when no paid skip is under way. Loading the slot reads it back: the same family (most of the family members the
// file names, at home and of the age it holds) goes on with the rest and is not charged again; another family drops
// it, with its "Time Skip" end record. The file always says what the save says: a skip started after the last save
// is not in it (nor is its charge in that save).
//
// Logged (the owner's rule: everything is logged; area 1 spec): a "Time Skip" record when it starts (years asked for,
// cost) and when it ends (years asked for, years lived, "Ended: finished." or "Ended: stopped early. <why>"), one
// "Time Warp" record for every step (the step's family members and age units; the price on the first step, $0 after;
// "Changed by: Choose Time Skip Amount (years X to Y of N)"), and every refusal or Cancel as a purchase record.
static const int kSkipMinYears = 1, kSkipMaxYears = 72, kSkipStepYears = 3;
static const int kSkipTicksPerYear = (int)B200TC_TICKS_PER_YEAR;
static const DWORD kSkipSettleMs = 1000;

static struct {
    bool active;
    bool free;
    int years;             // years asked for
    int done;              // years queued so far
    int stepYears;         // the years of the last step
    int price;             // paid once, with the first step
    bool settled;          // the last step has been given and the next 2-second step has been seen
    DWORD settledAt;
    unsigned members;      // the last step's family members
    int ageAt[30];         // their ages when it was queued
    bool charged;          // the first step is queued (and its price paid)
    DWORD clearSince;      // since when nothing has held the skip (no pause, no game dialog), seen without a gap
    DWORD lastSeen;        // the last look (0: none yet)
    UINT_PTR timer;        // the looks' timer while a skip is under way
} Skip;

// ---- what holds a step: the game paused, or one of the game's own dialogs up (b200_time_sites.py, "Choose Time Skip
// Amount holds its steps"). Every game dialog but the tutorial tip is made modal in ldwEventManager (DoModal with the
// flag 0; the generator proves there is no other flag in all 32 executables); the tip marks itself showing. The store
// and the other screens are scenes of their own: theMainScene is not subscribed then. Read only, never written.
static const unsigned kSkipMaxNodes = 4096;       // a list longer than this is not the game's: nothing is read from it
static const DWORD kSkipLookMs = 100, kSkipGapMs = 300;

// 1: a game dialog is up or theMainScene is not the scene being played; 0: neither; -1: the list cannot be read.
static int SkipGameScreenHeld() {
    const unsigned char *const *pmgr = (const unsigned char *const *)SITE(EVENT_MANAGER_PTR);
    const unsigned char *mgr = pmgr ? *pmgr : 0;
    if (!mgr) return -1;
    const unsigned char *list = *(const unsigned char *const *)mgr;
    if (!list) return -1;
    const unsigned char *node = *(const unsigned char *const *)list;
    bool main = false;
    for (unsigned n = 0; node; ++n) {
        if (n >= kSkipMaxNodes) return -1;
        if (node[B200TC_EVENT_NODE_MODAL]) return 1;
        const unsigned *handler = *(const unsigned *const *)node;
        if (handler && *handler == SITE(MAIN_SCENE_VTABLE)) main = true;
        node = *(const unsigned char *const *)(node + B200TC_EVENT_NODE_NEXT);
    }
    return main ? 0 : 1;
}

static bool SkipTipShowing() {
    const unsigned char *tip = (const unsigned char *)SITE(TUTORIAL_TIP);
    return tip && tip[B200TC_TUTORIAL_TIP_SHOWING] != 0;
}

static bool SkipHeld() { return GamePaused() || SkipTipShowing() || SkipGameScreenHeld() != 0; }

// One look (every kSkipLookMs while a skip is under way, and at every aging call): the clear time starts again from 0
// when something holds the skip, or when the game went longer than kSkipGapMs without a look (it was busy elsewhere).
static void SkipObserve() {
    DWORD now = GetTickCount();
    if (SkipHeld() || !Skip.lastSeen || now - Skip.lastSeen > kSkipGapMs) Skip.clearSince = now;
    Skip.lastSeen = now ? now : 1;
}

static VOID CALLBACK SkipLook(HWND, UINT, UINT_PTR, DWORD) {
    if (Skip.active) SkipObserve();
}

static void SkipLooksOn() {
    Skip.lastSeen = 0;
    SkipObserve();
    if (!Skip.timer) Skip.timer = SetTimer(0, 0, kSkipLookMs, SkipLook);
}

static void SkipLooksOff() {
    if (Skip.timer) KillTimer(0, Skip.timer);
    Skip.timer = 0;
}

// "1234" (no C runtime formatting in the dialog code).
static wchar_t *PutNumber(wchar_t *p, unsigned v) {
    wchar_t digits[16];
    int n = 0;
    do { digits[n++] = (wchar_t)(L'0' + v % 10); v /= 10; } while (v);
    while (n) *p++ = digits[--n];
    return p;
}

static int AgeOf(int index) {
    const unsigned char *v = VillagerByIndex(index);
    return v ? *(const int *)(v + B200TC_VILLAGER_AGE_OFFSET) : 0;
}

static bool AnyoneCanAge() {
    for (int i = 0; i < 30; ++i)
        if (Eligible(i)) return true;
    return false;
}

// The Family History log's "Time Skip" record (vf2history_b200.dll's B200History_TimeSkip, when it is loaded): `ended`
// 0 when it starts (years asked for, cost), else the plain sentence after "Ended: " (years asked for, years lived).
typedef void (__cdecl *HistoryTimeSkipFn)(int years, int cost, int lived, const char *ended);
static void SkipRecord(int years, int cost, int lived, const char *ended) {
    HMODULE history = GetModuleHandleW(L"vf2history_b200.dll");
    HistoryTimeSkipFn logged = history ? (HistoryTimeSkipFn)GetProcAddress(history, "B200History_TimeSkip") : 0;
    if (logged) logged(years, cost, lived, ended);
}

static const char *const kSkipItem = LOG_TEXT("Choose Time Skip Amount");

// The step's "Changed by:" words: "Choose Time Skip Amount (years X to Y of N)".
static void SkipChangedBy(char *out, int cap, int from, int to, int of) {
    char a[48], b[48];
    LogAscii(a, 48, "Choose Time Skip Amount (years ", (unsigned)from, " to ");
    LogAscii(b, 48, a, (unsigned)to, " of ");
    LogAscii(out, cap, b, (unsigned)of, ")");
}

// "1 year" / "N years" for a box: `one` and `many` (with its %s) are the translated words.
static void SkipYearsWords(wchar_t *out, int cap, int years, const wchar_t *one, const wchar_t *many) {
    wchar_t number[16];
    *PutNumber(number, (unsigned)years) = 0;
    FormatW(out, cap, years == 1 ? one : many, number, 0);
}

// ---- the skip's file, beside the slot's save (it survives a quit: VV's story_queue.inc)
// <save folder>\Virtual Families 2 Patcher Data\Time Skip\<save file>.dat, 164 bytes, little-endian 32-bit words:
//   "VF2TSKIP", version 2, years asked for, years lived, years left, money charged, free (1 / 0), the 30 household
//   slots' ages when it was written (-1: not at home), the step under way's years and the slots not yet given it
//   (bit i: slot i; 0 and 0: no step under way), then an FNV-1a hash of all of that. Years lived counts a step under
//   way; the slots not yet given it get it when the save is loaded again (the reviewer on #679: a save made while a
//   step was half given never gives it twice to those who had it). Version 1 (156 bytes, no step words: its years
//   lived already left out a step under way) is still read.
static const unsigned kSkipFileVersion = 2, kSkipFileBytes = 164, kSkipFileBytesV1 = 156;
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);

struct SkipFile {
    int years, done, left, charged, free;
    int age[30];
    int stepYears;          // the step under way when it was written (0: none)
    unsigned pending;       // the slots that had not yet been given it
};

static struct {
    bool pending;           // read at a load, not yet compared with the family at home
    SkipFile f;
    char path[VF2_LAYOUT_CAP];  // past MAX_PATH in a deep save folder: read by its long form (long_path.h)
    char older[VF2_LAYOUT_CAP];  // its older-layout path (a removal takes it from both places)
} Restore;

static unsigned SkipHash(const unsigned char *p, unsigned n) {
    unsigned h = 2166136261u;
    for (unsigned i = 0; i < n; ++i) { h ^= p[i]; h *= 16777619u; }
    return h;
}

static void Put32(unsigned char *p, unsigned v) {
    p[0] = (unsigned char)v; p[1] = (unsigned char)(v >> 8); p[2] = (unsigned char)(v >> 16); p[3] = (unsigned char)(v >> 24);
}
static unsigned Get32(const unsigned char *p) {
    return (unsigned)p[0] | (unsigned)p[1] << 8 | (unsigned)p[2] << 16 | (unsigned)p[3] << 24;
}

// The file of the save the game uses for `slot` (the game's own MakeGameStatePath, theGameState's vtable +0Ch), where
// the router says it is read and written (../common/save_layout.h): <save folder>\Virtual Families 2 Patcher
// Data\Time Skip\<save file>.dat, or the same name in the save's own Virtual Families 2 Patcher\Save <S>\Data\Time
// Skip. With `folders` the Patcher Data and Time Skip folders are made when the file is in the older place (an
// existing one is fine; the save's own folder is there already). `older` (optional, cap too) gets the older path and
// `link` (optional, cap too) the link that kept the file out of the save's own folder ("" none). False when it does
// not fit.
static bool SkipFilePath(void *state, int slot, char *out, unsigned cap, bool folders, char *older = 0,
                         char *link = 0) {
    if (!state || slot <= 0) return false;
    void **vtable = *(void ***)state;
    if (!vtable) return false;
    const char *save = ((MakePathFn)vtable[B200TC_LDW_PATH_VSLOT / 4])(state, slot);
    if (!save) return false;
    unsigned n = 0;
    while (save[n]) { if (++n >= MAX_PATH) return false; }
    char first[VF2_LAYOUT_CAP];
    if (!vf2_layout_older(save, VF2_KIND_TIME_SKIP, first, sizeof(first))) return false;
    int where = vf2_layout_route(first, out, cap, link, link ? cap : 0);   // fails when the older path does not fit
    if (where == VF2_LAYOUT_FAILED) return false;
    if (older) { unsigned i = 0; do { older[i] = first[i]; } while (first[i++]); }
    if (folders && where == VF2_LAYOUT_OLDER) {
        unsigned at = 0;
        while (out[at]) ++at;
        while (at > 0 && out[at - 1] != '\\') --at;          // the Time Skip folder ...
        out[at - 1] = 0;
        unsigned kind = at - 1;
        while (kind > 0 && out[kind - 1] != '\\') --kind;    // ... in the Patcher Data folder
        out[kind - 1] = 0;
        vf2_long_CreateDirectory(out, 0);
        out[kind - 1] = '\\';
        vf2_long_CreateDirectory(out, 0);
        out[at - 1] = '\\';
    }
    return true;
}

// A link kept the file out of the save's own folder: the writer says where it went (save_layout.h).
static void SkipLogLink(const char *link, const char *written) {
    char note[2 * VF2_LAYOUT_CAP + 64];
    Log("%s", vf2_layout_link_note(link, written, note, sizeof(note)));
}

// The whole file, or nothing (a damaged, short, long or wrong file is never used). Every file call here goes by
// ../common/long_path.h: a path past MAX_PATH (a deep save folder) by its long form, a shorter one as it always did.
static bool SkipFileRead(const char *path, SkipFile &f) {
    HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    unsigned char b[kSkipFileBytes + 1];
    DWORD got = 0;
    BOOL ok = ReadFile(h, b, kSkipFileBytes + 1, &got, 0);
    CloseHandle(h);
    static const unsigned char magic[8] = { 'V', 'F', '2', 'T', 'S', 'K', 'I', 'P' };
    if (!ok || (got != kSkipFileBytes && got != kSkipFileBytesV1)) return false;
    for (unsigned k = 0; k < 8; ++k) if (b[k] != magic[k]) return false;
    unsigned version = got == kSkipFileBytes ? kSkipFileVersion : 1;
    if (Get32(b + 8) != version || Get32(b + got - 4) != SkipHash(b, got - 4)) return false;
    f.years = (int)Get32(b + 12); f.done = (int)Get32(b + 16); f.left = (int)Get32(b + 20);
    f.charged = (int)Get32(b + 24); f.free = (int)Get32(b + 28);
    for (int i = 0; i < 30; ++i) f.age[i] = (int)Get32(b + 32 + 4 * i);
    f.stepYears = version >= 2 ? (int)Get32(b + 152) : 0;
    f.pending = version >= 2 ? Get32(b + 156) : 0;
    bool step = f.stepYears != 0 || f.pending != 0;
    if (step && (f.stepYears < 1 || f.stepYears > kSkipStepYears || f.stepYears > f.done || f.pending == 0 ||
                 (f.pending >> 30) != 0))
        return false;
    // years left is 0 only while the last step is under way
    return f.years >= kSkipMinYears && f.years <= kSkipMaxYears && f.done >= 0 && f.left >= (step ? 0 : 1)
           && f.done + f.left == f.years && f.charged >= 0 && (f.free == 0 || f.free == 1);
}

// Written whole to "<file>.new" (beside it, or in the older place when that file's own place in the save's own folder
// is a link: `link` is the file's own, as SkipFilePath gave it; save_layout.h), then moved over the file (a write cut
// short leaves the old file whole).
static bool SkipFileWrite(const char *path, const char *link, const SkipFile &f) {
    char temp[VF2_LAYOUT_CAP + 8], helperLink[VF2_LAYOUT_CAP + 8];
    if (!vf2_layout_temp(path, link, ".new", temp, sizeof(temp), helperLink, sizeof(helperLink))) return false;
    unsigned char b[kSkipFileBytes];
    static const unsigned char magic[8] = { 'V', 'F', '2', 'T', 'S', 'K', 'I', 'P' };
    for (unsigned k = 0; k < 8; ++k) b[k] = magic[k];
    Put32(b + 8, kSkipFileVersion);
    Put32(b + 12, (unsigned)f.years); Put32(b + 16, (unsigned)f.done); Put32(b + 20, (unsigned)f.left);
    Put32(b + 24, (unsigned)f.charged); Put32(b + 28, (unsigned)f.free);
    for (int i = 0; i < 30; ++i) Put32(b + 32 + 4 * i, (unsigned)f.age[i]);
    Put32(b + 152, (unsigned)f.stepYears); Put32(b + 156, f.pending);
    Put32(b + kSkipFileBytes - 4, SkipHash(b, kSkipFileBytes - 4));
    HANDLE h = vf2_long_CreateFile(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD put = 0;
    BOOL ok = WriteFile(h, b, kSkipFileBytes, &put, 0);
    CloseHandle(h);
    if (!ok || put != kSkipFileBytes) { vf2_long_DeleteFile(temp); return false; }
    if (!vf2_long_MoveFileEx(temp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        vf2_long_DeleteFile(temp);
        return false;
    }
    if (helperLink[0]) SkipLogLink(helperLink, temp);   // its temporary file was written in the older place (a link)
    return true;
}

// theGameState::Save of `slot` has written the save: the slot's file says the same. A paid skip under way is written,
// with the step under way and the slots not yet given it (those given it have it in this save: never twice); none
// removes the file. A file read at the last load and not yet compared with the family stays as it is.
static void SkipSaved(void *state, int slot) {
    if (Restore.pending) return;
    char path[VF2_LAYOUT_CAP], older[VF2_LAYOUT_CAP], link[VF2_LAYOUT_CAP];
    if (!SkipFilePath(state, slot, path, sizeof(path), Skip.active && Skip.charged, older, link)) return;
    if (!(Skip.active && Skip.charged)) { vf2_layout_remove(older); return; }   // from both places
    SkipFile f;
    unsigned pending = WarpUnderWay() ? WarpPending & Skip.members : 0;
    f.stepYears = pending ? Skip.stepYears : 0;
    f.pending = pending;
    f.done = Skip.done;                              // counts the step under way (its rest given at the load)
    f.years = Skip.years;
    f.left = Skip.years - f.done;
    f.charged = Skip.price;
    f.free = Skip.free ? 1 : 0;
    for (int i = 0; i < 30; ++i) f.age[i] = Eligible(i) ? AgeOf(i) : -1;
    if (SkipFileWrite(path, link, f) && link[0]) SkipLogLink(link, path);
}

// theGameState::Load of `slot` has read the save: the slot's file, if any, waits for the first aging call (the family
// is then at home as the save holds it) to be compared (SkipRestore).
static void SkipLoaded(void *state, int slot) {
    Restore.pending = false;
    if (!SkipFilePath(state, slot, Restore.path, sizeof(Restore.path), false, Restore.older)) return;
    Restore.pending = SkipFileRead(Restore.path, Restore.f);
}

static void TimeSkipDrop();

// The file read at the load, against the family now at home: most of the family members it names are at home, of
// the age it holds (up to a year more: the game's own catch-up), so the same family goes on with the rest, not charged
// again; else it is another family's, dropped with its end record, and the file goes.
static void SkipRestore() {
    Restore.pending = false;
    const SkipFile &f = Restore.f;
    int named = 0, same = 0;
    unsigned members = 0;
    for (int i = 0; i < 30; ++i) {
        if (f.age[i] < 0) continue;
        ++named;
        if (Eligible(i) && AgeOf(i) >= f.age[i] && AgeOf(i) <= f.age[i] + kSkipTicksPerYear) {
            ++same;
            members |= 1u << i;
        }
    }
    if (!named || 2 * same <= named) {
        SkipRecord(f.years, 0, f.done, LOG_TEXT("stopped early. Another family was loaded."));
        vf2_layout_remove(Restore.older);                // from both places
        return;
    }
    TimeSkipDrop();
    Skip.active = true;
    Skip.free = f.free != 0;
    Skip.years = f.years;
    Skip.done = f.done;
    Skip.price = f.charged;
    Skip.charged = true;                             // paid in the save: never again
    Skip.members = members;
    for (int i = 0; i < 30; ++i) Skip.ageAt[i] = (members & (1u << i)) ? AgeOf(i) : 0;
    Skip.stepYears = 0;
    Skip.settled = true;                             // the next step waits as any other: from now
    Skip.settledAt = GetTickCount();
    unsigned rest = f.pending & members;
    if (f.stepYears > 0 && rest) {
        // the step under way at the save: only the family members not yet given it get it now (no new record: the
        // step's Time Warp record was written when it was queued)
        int ticks = f.stepYears * kSkipTicksPerYear;
        StartTimeWarp(ticks);
        WarpPending &= rest;
        if (!WarpPending) WarpTicks = 0;
        Skip.stepYears = f.stepYears;
        for (int i = 0; i < 30; ++i)                 // as TimeSkipQueue left them: each one's age before the step
            if ((members & (1u << i)) && !(rest & (1u << i))) Skip.ageAt[i] -= ticks;
        Skip.settled = !WarpPending;
    }
    SkipLooksOn();
}

// Queues the next step: at most kSkipStepYears of the years left, for everyone at home who can age. The years
// queued; 0 when nobody can age (nothing is queued then).
static int TimeSkipQueue() {
    int left = Skip.years - Skip.done;
    int years = left < kSkipStepYears ? left : kSkipStepYears;
    if (years <= 0) return 0;
    StartTimeWarp(years * kSkipTicksPerYear);
    if (!WarpPending) return 0;
    Skip.members = WarpPending;
    for (int i = 0; i < 30; ++i) Skip.ageAt[i] = (WarpPending & (1u << i)) ? AgeOf(i) : 0;
    Skip.stepYears = years;
    Skip.done += years;
    Skip.settled = false;
    return years;
}

// The same family as the last step: one of its members is still at home and has been given the step.
static bool TimeSkipSameFamily() {
    for (int i = 0; i < 30; ++i)
        if ((Skip.members & (1u << i)) && Eligible(i) && AgeOf(i) >= Skip.ageAt[i] + Skip.stepYears * kSkipTicksPerYear)
            return true;
    return false;
}

static void TimeSkipDrop() {
    Skip.active = false;
    SkipLooksOff();
}

// Ends a skip with its record: a paid one with its "Time Skip" end record ("stopped early. <why>"), one not yet started
// (nothing queued or paid) as a refused purchase.
static void TimeSkipStop(const char *endedWhy, const char *refusedWhy) {
    TimeSkipDrop();
    if (Skip.charged) SkipRecord(Skip.years, 0, Skip.done, endedWhy);
    else LogPurchase(kPurchaseRefused, kSkipItem, 0, Skip.price, refusedWhy);
}

// "Time Skip" / "N years have passed.", in a message box as the rest of this window. (The game's own island-event
// popup is drawn over the main scene the executable hands it at its own delivery points; this DLL has no such point,
// so it does not use it.)
static void TimeSkipNotice(int years) {
    wchar_t text[400];
    SkipYearsWords(text, 400, years, TRW(L"1 year has passed."), TRW(L"%s years have passed."));
    const wchar_t *title = TRW(L"Time Skip");
    LeaveFullscreen windowed;
    MessageBoxW(GetActiveWindow(), text, title, MB_OK | MB_ICONINFORMATION);
}

// Ends a skip nobody at home can go on with (they died or left during the last step): logged, no notice.
static void TimeSkipStopIfNobody() {
    if (!Skip.active || WarpUnderWay() || AnyoneCanAge()) return;
    TimeSkipStop(LOG_TEXT("stopped early. Nobody at home can move forward in time."),
                 LOG_TEXT("Nobody at home could move forward in time when the first Time Warp was due."));
}

// The first step could not be paid (the money was spent since the click): nothing is queued or charged.
static void TimeSkipNoMoney() {
    wchar_t money[24], text[400];
    *PutMoney(money, (unsigned)Skip.price) = 0;
    TimeSkipStop(LOG_TEXT("stopped early. The family no longer had the money."),
                 LOG_TEXT("The family no longer had the money when the first Time Warp was due."));
    FormatW(text, 400, TRW(L"Your family no longer has %s, the price of Choose Time Skip Amount (the same as the store's "
                           L"Time Warp), so the time skip did not start. No money has been deducted."), money, 0);
    LeaveFullscreen windowed;
    MessageBoxW(GetActiveWindow(), text, TRW(L"Choose Time Skip Amount"), MB_OK | MB_ICONINFORMATION);
}

// From the aging wrapper (the game's own 2-second steps, and its time sync when the main scene comes back): every step,
// the first too, is queued here, never by the button, and only when the game has run unpaused with none of its own
// dialogs up for kSkipSettleMs since the last step was given and since anything last held it. The first aging call
// after a load first compares the slot's file with the family (SkipRestore).
static struct { bool waiting; int price; } SkipUnpaidDropped;

static void SkipDroppedAtLoad() {
    if (!Skip.active || Skip.charged) return;
    SkipUnpaidDropped.waiting = true;
    SkipUnpaidDropped.price = Skip.price;
}

static void TimeSkipStep() {
    if (SkipUnpaidDropped.waiting) {
        SkipUnpaidDropped.waiting = false;
        LogPurchase(kPurchaseRefused, kSkipItem, 0, SkipUnpaidDropped.price,
                    LOG_TEXT("A save was loaded before the first Time Warp was due, so the time skip bought before it "
                             "did not start. Nothing was charged."));
    }
    if (Restore.pending) SkipRestore();
    if (!Skip.active) return;
    SkipObserve();
    if (WarpUnderWay()) return;
    DWORD now = GetTickCount();
    if (!Skip.settled) {
        Skip.settled = true;      // the last step has been given: the game runs on before the next
        Skip.settledAt = now;
        return;
    }
    if (SkipHeld() || now - Skip.settledAt < kSkipSettleMs || now - Skip.clearSince < kSkipSettleMs) return;
    if (Skip.charged && !TimeSkipSameFamily()) {
        if (AnyoneCanAge()) TimeSkipStop(LOG_TEXT("stopped early. Another family is at home."), 0);
        else TimeSkipStopIfNobody();
        return;
    }
    if (Skip.done >= Skip.years) {
        TimeSkipDrop();
        SkipRecord(Skip.years, 0, Skip.done, LOG_TEXT("finished."));
        TimeSkipNotice(Skip.done);
        return;
    }
    if (!Skip.charged && Skip.price && *Money < (double)Skip.price) {
        TimeSkipNoMoney();
        return;
    }
    int from = Skip.done + 1;
    if (!TimeSkipQueue()) {
        TimeSkipStopIfNobody();
        return;
    }
    int cost = 0;
    if (!Skip.charged) {                            // the first step: the price, once
        Skip.charged = true;
        cost = Skip.price;
        if (cost) MoneySpend(Money, -(float)cost, false);
        SkipRecord(Skip.years, cost, 0, 0);
    }
    char by[96];
    SkipChangedBy(by, 96, from, Skip.done, Skip.years);
    LogTimeWarp(WarpPending, Skip.stepYears * kSkipTicksPerYear, cost, Skip.free, by);
}

// While a skip is under way, a Time Warp or another skip would replace its queued step: refused with VV's words
// ("Not right now", area 1 spec), the years still to come.
static bool TimeSkipBusy(HWND dlg) {
    TimeSkipStopIfNobody();
    if (!Skip.active) return false;
    wchar_t left[200], text[600];
    SkipYearsWords(left, 200, Skip.years - Skip.done, TRW(L"1 more year"), TRW(L"%s more years"));
    FormatW(text, 600, TRW(L"A time skip is already under way (%s to go). Keep the game running until it is done."),
            left, 0);
    MessageBoxW(dlg, text, TRW(L"Not right now"), MB_OK | MB_ICONINFORMATION);
    return true;
}

// ---- the years box (Virtual Families 1's and VV's dialog 311: "How many years to skip? (1-72)", a 2-character
// number box holding 1, focused and selected, "years", a note, OK and Cancel)
enum { ID_TS_YEARS = 590, ID_TS_NOTE };

// The price a purchase now would pay (0 when free or not known).
static int PurchasePriceNow() {
    if (FreeAndGuaranteedCheats()) return 0;
    int price = TimeWarpPrice();
    return price < 0 ? 0 : price;
}

static void SkipYearsFocus(HWND dlg) {
    SetFocus(GetDlgItem(dlg, ID_TS_YEARS));
    SendDlgItemMessageW(dlg, ID_TS_YEARS, EM_SETSEL, 0, -1);
}

static INT_PTR CALLBACK SkipYearsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        SendDlgItemMessageW(dlg, ID_TS_YEARS, EM_LIMITTEXT, 2, 0);
        SetDlgItemInt(dlg, ID_TS_YEARS, (UINT)kSkipMinYears, FALSE);
        wchar_t note[800], money[24];
        int price = PurchasePriceNow();
        if (price) {
            *PutMoney(money, (unsigned)price) = 0;
            FormatW(note, 800, TRW(L"The family moves forward one Time Warp at a time (up to 3 years each), and the "
                                   L"game runs normally after each: birthdays, babies, leaving home and old age all "
                                   L"happen as after a Time Warp. It costs %s once, the Time Warp's price. Keep the "
                                   L"game running (not paused) until it is done."), money, 0);
        } else {
            FormatW(note, 800, TRW(L"The family moves forward one Time Warp at a time (up to 3 years each), and the "
                                   L"game runs normally after each: birthdays, babies, leaving home and old age all "
                                   L"happen as after a Time Warp. It is free: Free and Guaranteed Cheats is on. Keep "
                                   L"the game running (not paused) until it is done."), 0, 0);
        }
        SetDlgItemTextW(dlg, ID_TS_NOTE, note);
        SkipYearsFocus(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return FALSE;                               // the focus is set: the years box, its 1 selected
    }
    case WM_COMMAND:
        if (LOWORD(wp) == IDOK) {
            BOOL ok = FALSE;
            UINT years = GetDlgItemInt(dlg, ID_TS_YEARS, &ok, FALSE);
            if (!ok || years < (UINT)kSkipMinYears || years > (UINT)kSkipMaxYears) {
                MessageBoxW(dlg, TRW(L"Enter a number of years from 1 to 72."), TRW(L"Choose Time Skip Amount"),
                            MB_OK | MB_ICONINFORMATION);
                SkipYearsFocus(dlg);
                return TRUE;
            }
            EndDialog(dlg, (INT_PTR)years);
        } else if (LOWORD(wp) == IDCANCEL) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template SkipTemplate;  // file scope, as TimeTemplate

static int AskSkipYears(HWND owner) {
    Template &t = SkipTemplate;
    t.Begin(TRW(L"Choose Time Skip Amount"), 260, 112, 6);
    t.Item(STATIC, SS_LEFT, 8, 10, 150, 10, -1, TRW(L"How many years to skip? (1-72)"));
    t.Item(EDIT, ES_LEFT | ES_NUMBER | WS_BORDER | WS_TABSTOP, 160, 8, 40, 13, ID_TS_YEARS, L"");
    t.Item(STATIC, SS_LEFT, 204, 10, 48, 10, -1, TRW(L"years"));
    t.Item(STATIC, SS_LEFT, 8, 28, 244, 56, ID_TS_NOTE, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 120, 90, 64, 16, IDOK, TRW(L"OK"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 188, 90, 64, 16, IDCANCEL, TRW(L"Cancel"));
    return (int)DialogBoxIndirectParamW(ThisModule, t.Get(), owner, SkipYearsProc, 0);
}

// The Choose Time Skip Amount button (Time Controls, and Upgrade Me!'s row through B200Time_ChooseTimeSkip),
// in VV's order (area 1 spec): refused while the game is paused, while a skip or a Time Warp is under way, and when
// nobody at home can move forward in time; then the years, the price question (OK / Cancel), the money, and the start.
// Nothing is queued or paid here: TimeSkipStep queues the first step, and pays the price once, when the game has run
// unpaused with none of its dialogs up for a moment. Free with Free and Guaranteed Cheats ($0). Every refusal and
// Cancel is logged. True when the skip is on its way.
static bool TimeSkipClicked(HWND dlg) {
    const wchar_t *title = TRW(L"Choose Time Skip Amount");
    if (GamePaused()) {
        MessageBoxW(dlg, TRW(L"Choose Time Skip Amount is unavailable while the game is paused. No money has been "
                             L"deducted."), title, MB_OK | MB_ICONINFORMATION);
        LogPurchase(kPurchaseRefused, kSkipItem, 0, PurchasePriceNow(), LOG_TEXT("The game is paused."));
        return false;
    }
    if (TimeSkipBusy(dlg)) {
        LogPurchase(kPurchaseRefused, kSkipItem, 0, PurchasePriceNow(), LOG_TEXT("A time skip is already under way."));
        return false;
    }
    if (WarpUnderWay()) {
        MessageBoxW(dlg, TRW(L"A Time Warp is already on its way. Keep the game running until it is done, then choose "
                             L"the time skip."), TRW(L"Not right now"), MB_OK | MB_ICONINFORMATION);
        LogPurchase(kPurchaseRefused, kSkipItem, 0, PurchasePriceNow(), LOG_TEXT("A Time Warp is under way."));
        return false;
    }
    if (!AnyoneCanAge()) {
        MessageBoxW(dlg, TRW(L"Nobody at home can move forward in time. No money has been deducted."), title,
                    MB_OK | MB_ICONINFORMATION);
        LogPurchase(kPurchaseRefused, kSkipItem, 0, PurchasePriceNow(), LOG_TEXT("Nobody at home can move forward in time."));
        return false;
    }
    bool free = FreeAndGuaranteedCheats();
    int cost = TimeWarpPrice();
    if (!free && cost < 0) {
        MessageBoxW(dlg, TRW(L"The time skip's price cannot be read: the game does not know the store's Time Warp. "
                             L"No money has been deducted."), title, MB_OK | MB_ICONINFORMATION);
        LogPurchase(kPurchaseRefused, kSkipItem, 0, 0, LOG_TEXT("The price could not be read."));
        return false;
    }
    int price = free ? 0 : cost;
    int years = AskSkipYears(dlg);
    if (years < kSkipMinYears || years > kSkipMaxYears) {
        LogPurchase(kPurchaseCancelled, kSkipItem, 0, price, LOG_TEXT("Cancel, Esc or the window's X on the years box."));
        return false;
    }
    char yearsLine[32];
    LogAscii(yearsLine, 32, "Years: ", (unsigned)years, "");
    wchar_t text[1200], words[200], money[24];
    *PutMoney(money, (unsigned)price) = 0;
    // "Do you want to buy Choose Time Skip Amount (N years) for $X?\r\nThe family moves forward N years, one Time Warp
    // at a time.\r\nPress OK to confirm, or Cancel." (VV's three lines, $ for its tech points)
    SkipYearsWords(words, 200, years, TRW(L"1 year"), TRW(L"%s years"));
    FormatW(text, 1200, TRW(L"Do you want to buy Choose Time Skip Amount (%s) for %s?"), words, money);
    int at = 0;
    while (text[at]) ++at;
    {
        wchar_t moves[400];
        FormatW(moves, 400, TRW(L"The family moves forward %s, one Time Warp at a time."), words, 0);
        FormatW(text + at, 1200 - at, L"\r\n%s\r\n%s", moves, TRW(L"Press OK to confirm, or Cancel."));
    }
    if (MessageBoxW(dlg, text, title, MB_OKCANCEL | MB_ICONQUESTION) != IDOK) {
        LogPurchase(kPurchaseCancelled, kSkipItem, yearsLine, price, LOG_TEXT("Cancel on the price question."));
        return false;
    }
    if (price && *Money < (double)price) {
        wchar_t have[24];
        *PutMoney(have, Dollars()) = 0;
        FormatW(text, 1200, TRW(L"This costs %s, and your family has %s."), money, have);
        MessageBoxW(dlg, text, TRW(L"Not enough money"), MB_OK | MB_ICONINFORMATION);
        char how[80];
        LogAscii(how, 80, "Not enough money: the family has $", Dollars(), ".");
        LogPurchase(kPurchaseRefused, kSkipItem, yearsLine, price, how);
        return false;
    }
    Skip.active = true;
    Skip.free = free;
    Skip.years = years;
    Skip.done = 0;
    Skip.price = price;
    Skip.charged = false;
    Skip.members = 0;
    Skip.settled = true;                            // the first step waits as any other: from now
    Skip.settledAt = GetTickCount();
    SkipLooksOn();
    SkipYearsWords(words, 200, years, TRW(L"1 year"), TRW(L"%s years"));
    FormatW(text, 1200, TRW(L"The time skip of %s is on its way: the first Time Warp comes once the game has run for a "
                            L"moment. Keep the game running (not paused): a message will say when it is done."), words, 0);
    MessageBoxW(dlg, text, title, MB_OK | MB_ICONINFORMATION);
    return true;
}

// The Time Warp button: refused (nothing changes) when the family cannot pay the store's price; else
// asked, then everyone at home is queued and the price is paid. Free with Free and Guaranteed Cheats.
// Nothing is paid when nobody at home can age. While a warp is still on its way (someone has not been given its
// years yet) a second press is refused and nothing is paid: StartTimeWarp would queue the same family again, so the
// second price bought nothing (a bug found while porting Choose Time Skip Amount, 2026-12-08). While a time skip is
// under way it is refused too (area 1 spec), with the skip's own "Not right now" words.
static void TimeWarpClicked(HWND dlg) {
    const wchar_t *title = TRW(L"Time Warp");
    const char *item = LOG_TEXT("Time Warp");
    if (TimeSkipBusy(dlg)) {
        LogPurchase(kPurchaseRefused, item, 0, PurchasePriceNow(), LOG_TEXT("A time skip is under way."));
        return;
    }
    if (WarpUnderWay()) {
        MessageBoxW(dlg, TRW(L"A time warp is already on its way. Keep the game running until it is done. Nothing "
                             L"was charged."), title, MB_OK | MB_ICONINFORMATION);
        LogPurchase(kPurchaseRefused, item, 0, PurchasePriceNow(), LOG_TEXT("A Time Warp is already on its way."));
        return;
    }
    bool free = FreeAndGuaranteedCheats();
    int price = TimeWarpPrice();
    wchar_t text[800];
    wchar_t cost[24], have[24];
    if (!free && price < 0) {
        MessageBoxW(dlg, TRW(L"The game does not know the store's Time Warp, so its price cannot be read. Nothing "
                             L"was changed."), title, MB_OK | MB_ICONINFORMATION);
        LogPurchase(kPurchaseRefused, item, 0, 0, LOG_TEXT("The price could not be read."));
        return;
    }
    if (!free && *Money < (double)price) {
        *PutMoney(cost, (unsigned)price) = 0;
        *PutMoney(have, Dollars()) = 0;
        FormatW(text, 800, TRW(L"The Time Warp costs %s, the same as the store's Time Warp. Your family has %s, which "
                               L"is not enough. Nothing was changed."), cost, have);
        MessageBoxW(dlg, text, title, MB_OK | MB_ICONINFORMATION);
        char how[80];
        LogAscii(how, 80, "Not enough money: the family has $", Dollars(), ".");
        LogPurchase(kPurchaseRefused, item, 0, price, how);
        return;
    }
    if (free) {
        FormatW(text, 800, TRW(L"Everyone at home ages at once, with every normal rule: birthdays, leaving home, and "
                               L"old age. It is free: Free and Guaranteed Cheats is on. Continue?"), 0, 0);
    } else {
        *PutMoney(cost, (unsigned)price) = 0;
        FormatW(text, 800, TRW(L"Everyone at home ages at once, with every normal rule: birthdays, leaving home, and "
                               L"old age. It costs %s, the store's Time Warp price. Continue?"), cost, 0);
    }
    if (MessageBoxW(dlg, text, title, MB_YESNO | MB_ICONQUESTION) != IDYES) {
        LogPurchase(kPurchaseCancelled, item, 0, free ? 0 : price, LOG_TEXT("No on the price question."));
        return;
    }
    StartTimeWarp(kWarpTicks);
    if (WarpPending && !free) MoneySpend(Money, -(float)price, false);
    LogTimeWarp(WarpPending, kWarpTicks, free ? 0 : price, free, LOG_TEXT("Time Warp"));
    if (!WarpPending) LogPurchase(kPurchaseRefused, item, 0, free ? 0 : price, LOG_TEXT("Nobody at home can move forward in time."));
}

// The Choose Time Skip Amount button's label (area 1 spec; the same on Time Controls and in Upgrade Me!):
// "Choose Time Skip Amount ($N)...", "Choose Time Skip Amount (free)..." with Free and Guaranteed Cheats.
static void SkipButtonLabel(wchar_t *out, int cap) {
    if (FreeAndGuaranteedCheats()) {
        FormatW(out, cap, TRW(L"Choose Time Skip Amount (free)..."), 0, 0);
        return;
    }
    int price = TimeWarpPrice();
    wchar_t money[24];
    if (price >= 0) *PutMoney(money, (unsigned)price) = 0;
    FormatW(out, cap, TRW(L"Choose Time Skip Amount (%s)..."), price >= 0 ? money : TRW(L"unavailable"), 0);
}

static void RefreshTime(HWND dlg) {
    int speed = UnderlyingSpeed();
    const wchar_t *name = speed == (int)B200TC_SPEED_SLOW ? TRW(L"slow") : speed == (int)B200TC_SPEED_NORMAL ? TRW(L"normal")
                        : speed == (int)B200TC_SPEED_FAST ? TRW(L"fast") : speed == (int)B200TC_SPEED_5X ? TRW(L"5x")
                        : speed == (int)B200TC_SPEED_10X ? TRW(L"10x") : TRW(L"custom");
    wchar_t s[800];
    const wchar_t *state = GamePaused() ? TRW(L"Paused") : TRW(L"Running");
    FormatW(s, 800, WarpUnderWay() ? TRW(L"%s. Speed: %s. A time warp is under way.") : TRW(L"%s. Speed: %s."), state, name);
    if (Skip.active) FormatW(s, 800, TRW(L"%s. Speed: %s. A time skip is under way."), state, name);
    SetDlgItemTextW(dlg, ID_TC_STATUS, s);
}

static INT_PTR CALLBACK TimeProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: RefreshTime(dlg); scroll_both_attach(dlg); return TRUE;
    case WM_COMMAND:
        switch (LOWORD(wp)) {
        case ID_TC_PAUSE: PauseGame(); break;
        case ID_TC_RESUME: ResumeGame(); break;
        case ID_TC_SLOW: ChooseSpeed(B200TC_SPEED_SLOW); break;
        case ID_TC_NORMAL: ChooseSpeed(B200TC_SPEED_NORMAL); break;
        case ID_TC_FAST: ChooseSpeed(B200TC_SPEED_FAST); break;
        case ID_TC_X5: ChooseSpeed(B200TC_SPEED_5X); break;
        case ID_TC_X10: ChooseSpeed(B200TC_SPEED_10X); break;
        case ID_TC_WARP: TimeWarpClicked(dlg); break;
        case ID_TC_SKIP: TimeSkipClicked(dlg); break;
        case IDOK: case IDCANCEL: EndDialog(dlg, 0); return TRUE;
        }
        RefreshTime(dlg);
        return TRUE;
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template TimeTemplate;  // file scope: no run-time initialiser, no C runtime guard

static void ShowTimeControls(HWND owner) {
    Template &t = TimeTemplate;
    // The button names its price as the store has it when the dialog opens.
    wchar_t warpLabel[160];
    wchar_t price_text[24];
    const wchar_t *shown;
    int price = TimeWarpPrice();
    if (FreeAndGuaranteedCheats()) shown = TRW(L"free");
    else if (price >= 0) { *PutMoney(price_text, (unsigned)price) = 0; shown = price_text; }
    else shown = TRW(L"unavailable");
    FormatW(warpLabel, 160, TRW(L"Time Warp: +3 years (%s)"), shown, 0);
    wchar_t skipLabel[160];
    SkipButtonLabel(skipLabel, 160);
    t.Begin(TRW(L"Time Controls"), 250, 170, 11);
    t.Item(STATIC, SS_LEFT, 10, 8, 230, 12, ID_TC_STATUS, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 24, 112, 16, ID_TC_PAUSE, TRW(L"Pause"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 128, 24, 112, 16, ID_TC_RESUME, TRW(L"Resume"));
    // Virtual Villagers' three speeds, then the two faster extras.
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 48, 73, 16, ID_TC_SLOW, TRW(L"Slow"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 88, 48, 74, 16, ID_TC_NORMAL, TRW(L"Normal"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 167, 48, 73, 16, ID_TC_FAST, TRW(L"Fast"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 68, 112, 16, ID_TC_X5, TRW(L"5x"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 128, 68, 112, 16, ID_TC_X10, TRW(L"10x"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 94, 230, 16, ID_TC_WARP, warpLabel);
    // Choose Time Skip Amount (the Virtual Villagers patcher's Story / Cheat Upgrades row), at the Time Warp's price.
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 114, 230, 16, ID_TC_SKIP, skipLabel);
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 165, 146, 75, 16, IDOK, TRW(L"Close"));
    DialogBoxIndirectParamW(ThisModule, t.Get(), owner, TimeProc, 0);
}

// ---------------------------------------------------------------- Settings hooks
// Add the button: the constructor's own sequence for its Evict button (new,
// GetImageGrid, ldwButton, SetText with the dialog's colour and Evict's font,
// AddControl). Its x is 30 (the mirror of Evict's 466 about Done); its y is
// Evict's: the dialog's height - Done's height - 1Eh, from Done's own height
// virtual as the constructor reads it.
static void __cdecl AddTimeButton(unsigned char *dialog) {
    void *done = *(void **)(dialog + B200TC_OPTIONS_DONE_BUTTON_FIELD);
    if (!done) return;
    void **vtable = *(void ***)done;
    int height = ((ControlSizeFn)vtable[B200TC_CONTROL_HEIGHT_VOFFSET / 4])(done);
    int top = *(int *)(dialog + B200TC_SCENE_TOP_FIELD);
    int bottom = *(int *)(dialog + B200TC_SCENE_BOTTOM_FIELD);
    ldwPoint pos = { (int)B200TC_OPTIONS_TIME_X,
                     (bottom - top) - height - (int)B200TC_OPTIONS_BUTTON_BOTTOM_MARGIN };
    void *memory = GameNew(0x14);
    if (!memory) return;
    void *grid = GetImageGrid(GraphicsGet(), B200TC_OPTIONS_BUTTON_IMAGE);
    void *button = ButtonCtor(memory, kTimeButtonId, grid, pos, dialog, false);
    unsigned colour = *(unsigned *)SITE(OPTIONS_TEXT_COLOUR);
    void *font = GetEvictFont(*(void **)(dialog + B200TC_OPTIONS_STRING_MANAGER_FIELD));
    ButtonSetText(button, TRA("Time Controls", 24), colour, colour, colour, font);
    AddControl(dialog, button);
}

// The constructor's last call, `call SetChecked` (ecx = the last check box,
// one bool argument, ret 4), lands here with ebx = the dialog. The same call,
// then the button. eax, ecx and edx are dead when the constructor resumes;
// AddTimeButton (cdecl) keeps ebx, esi, edi and ebp.
static __declspec(naked) void OptionsCtorLastCall() {
    __asm {
        push dword ptr [esp + 4]
        call dword ptr [NativeSetChecked]
        push ebx
        call AddTimeButton
        add esp, 4
        ret 4
    }
}

// ---------------------------------------------------------------- the Pause Game row
// Owner, 2026-12-07: "why is the pause button blank when i change time controls". The Settings window's Draw
// (vtable slot 13) draws the Pause Game row's two boxes only when the speed field is >= 999 (paused) or exactly 10
// (normal); a Time Controls speed (20, 5, 2, 1) drew neither box. Its mouse handler (slot 1) pauses with +999, which
// keeps a Time Controls speed riding along, but its No sets the field to 10 and the game to normal speed.
// The speed field of the window's own theGameState ([dialog+80h]).
static int *DialogSpeedField(void *dialog) {
    unsigned char *state = dialog ? *(unsigned char **)((unsigned char *)dialog + B200TC_OPTIONS_GAME_STATE_FIELD) : 0;
    return state ? (int *)(state + B200TC_GAME_STATE_SPEED_FIELD) : 0;
}

// Running at a speed Time Controls chose: neither the stock normal speed nor paused.
static bool TimeControlsSpeed(int field) {
    return field > 0 && field < (int)B200TC_PAUSED_OFFSET && field != (int)B200TC_SPEED_NORMAL;
}

// Draw: while running at a Time Controls speed, the row is drawn as the stock game draws "running" (the field reads
// normal for that one draw, then holds its speed again). Paused (any speed riding along) is drawn as paused already.
static void __fastcall OptionsDraw(void *dialog) {
    int *field = DialogSpeedField(dialog);
    int speed = field ? *field : 0;
    bool swap = field && TimeControlsSpeed(speed);
    if (swap) *field = (int)B200TC_SPEED_NORMAL;
    NativeOptionsDraw(dialog);
    if (swap) *field = speed;
}

// The mouse handler: Yes pauses as before. No (the stock code: SetSpeed(10), field = 10) resumes at the speed the
// game ran at before, as the Space key and Time Controls' Resume do, and changes nothing while already running.
static bool __fastcall OptionsMouse(void *dialog, void *, int a, int b, int c) {
    int *field = DialogSpeedField(dialog);
    int before = field ? *field : 0;
    bool handled = NativeOptionsMouse(dialog, a, b, c);
    if (field && *field == (int)B200TC_SPEED_NORMAL && before != (int)B200TC_SPEED_NORMAL) {
        int speed = before >= (int)B200TC_PAUSED_OFFSET ? before - (int)B200TC_PAUSED_OFFSET : before;
        if (TimeControlsSpeed(speed)) {
            SetSpeed(GameTime, speed);
            *field = speed;
        }
    }
    return handled;
}

static bool __fastcall OptionsHandleMessage(void *dialog, void *, int message, long param) {
    if (message == B200TC_MESSAGE_BUTTON_CLICKED && param == kTimeButtonId) {
        LeaveFullscreen windowed;
        ShowTimeControls(GetActiveWindow());
        return true;
    }
    return NativeOptionsHandleMessage(dialog, message, param);
}

static void PlanTimeControls(Plan &plan) {
    plan.Retarget(SITE(OPTIONS_CTOR_LAST_CALL), (const void *)&OptionsCtorLastCall);
    plan.Slot(SITE(OPTIONS_SLOT_HANDLE_MESSAGE), (const void *)&OptionsHandleMessage);
    plan.Slot(SITE(OPTIONS_SLOT_DRAW), (const void *)&OptionsDraw);
    plan.Slot(SITE(OPTIONS_SLOT_MOUSE), (const void *)&OptionsMouse);
    plan.Retarget(SITE(TIMEFLOW_INCREMENT_AGE_CALL), (const void *)&IncrementAgeWithWarp);
    plan.Slot(SITE(GAME_STATE_SLOT_SAVE), (const void *)&GameStateSaveSlot);
    plan.Slot(SITE(GAME_STATE_SLOT_LOAD), (const void *)&GameStateLoadSlot);
}
