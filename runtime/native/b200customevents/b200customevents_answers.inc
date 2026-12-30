// b200customevents_answers.inc -- included by b200customevents.cpp: a question with 5 to 7 answers in ONE of the game's
// popups, and the number keys.
//
// The executable's popup (VF2EventPopupShow) takes at most 4 answers. With more, it is given the first 4 and the text
// with empty lines after it, so its panel is tall enough; while it runs, the start of ldwDialog::DoModal goes to
// CeAnswersModal here, which gets the finished dialog just before it is shown:
//   * the buttons of answers 5 to 7 are made as the first four are (their own picture, font and colors), and all of them
//     are placed one under the other over the empty lines (CeAnswersPlace: the panel grows in steps, and what is on it
//     stays in its middle, so where they go is worked out from what the popup measured);
//   * the dialog's own table of functions (the executable's writable copy) sends the clicks here: the answer is kept, and
//     the dialog is told that its first answer and then its OK were clicked, so it closes the way it always does. The
//     chosen answer's result then shows in a popup of its own (CeAsk).
//   * each frame the number keys pick an answer while the answers show, and Enter and Esc press OK while OK shows. A key
//     that was already down when the popup came does nothing until it is let go. (Also with 0 to 4 answers.)
// It is used only when all of it is sure to fit: every place in the executable found once (b200events_sites.h), every
// answer on one line of its button, and no scrolling text. Else the question goes on two popups (CeAskOnPages).

// CE_TEXT_GAP: the least room between the text and the first answer; CE_PANEL_EDGE: between the last one and the panel's
// bottom (its frame and a little more).
enum { CE_EXTRA_ANSWERS = CE_MAX_CHOICES - CE_POPUP_CHOICES, CE_ANSWER_ID = 30, CE_ANSWER_GAP = 4, CE_LABEL_PAD = 12,
       CE_DIALOG_TOP = 0x18, CE_DIALOG_BOTTOM = 0x20, CE_TEXT_GAP = 6, CE_PANEL_EDGE = 24, CE_MOST_LINES = 24 };

// ldwButton: its id +04h, its parts +10h (x +08h, y +0Ch, the picture +3Ch, the font +60h, three colors +64h). A control's
// functions: +00h delete, +04h SetPos(x, y), +0Ch width, +10h height. A scene's controls: [[scene + 4] + 18h], a list of
// { control, next }.
typedef void *(__fastcall *CeButtonCtorFn)(void *self, void *, int id, void *grid, int x, int y, void *scene, int on);
typedef void (__fastcall *CeSetTextFn)(void *self, void *, const char *text, unsigned a, unsigned b, unsigned c, void *font);
typedef void (__fastcall *CeControlFn)(void *scene, void *, void *control);
typedef int (__fastcall *CeWidthFn)(void *font, void *, const char *text, float scale);
typedef int (__fastcall *CeModalFn)(void *dialog, void *, void *scene, int flag);
typedef bool (__fastcall *CeMessageFn)(void *dialog, void *, int message, long param);
typedef bool (__fastcall *CeDoneFn)(void *dialog, void *);

struct CeAnswers {
    bool probe;                 // only measure: the dialog is not shown
    int count;                  // the question's answers (all of them)
    const char *const *labels;  // as the game draws them
    int close;                  // from one button's top to the next one's, with more than 4
    int from;                   // the first one's top then
    int want;                   // where the popup itself must have put it: elsewhere, the text was cut short and scrolls
    bool seen, shown, fits;     // the dialog came; it was shown; its answers are measured, and each is on one line
    int top, height, step;      // of the first four: the first one's top, a button's height, from one top to the next
    int panelTop, panelBottom;
    int pick;                   // -1: not answered
    void *dialog;
    void **table;               // the dialog's functions
    CeMessageFn message;        // the executable's own
    CeDoneFn done;
    void *extra[CE_EXTRA_ANSWERS];
    bool down[9 + 2];           // the keys as they were: 1..9, Enter, Esc
};
static CeAnswers *gCeAnswers;   // the popup now shown (one at a time)
static unsigned char gCeModalStart[5];
#ifdef B200CUSTOMEVENTS_TEST
static bool (*gTestKey)(int key);
static bool gTestModalLocked;   // DoModal's start cannot be changed
#endif

static bool CeKeyDown(int key) {
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestKey) return gTestKey(key);
#endif
    DWORD process = 0;
    GetWindowThreadProcessId(GetForegroundWindow(), &process);
    return process == GetCurrentProcessId() && (GetAsyncKeyState(key) & 0x8000) != 0;
}
static bool CeAnswerKey(int k) {        // k 0..8: 1..9 (also on the number pad), 9 Enter, 10 Esc
    if (k == 9) return CeKeyDown(VK_RETURN);
    if (k == 10) return CeKeyDown(VK_ESCAPE);
    return CeKeyDown('1' + k) || CeKeyDown(VK_NUMPAD1 + k);
}

static int *CeButtonParts(void *button) { return *(int **)((char *)button + 0x10); }
static void CeButtonPlace(void *button, int x, int y) {
    typedef void (__fastcall *PlaceFn)(void *self, void *, int x, int y);
    ((PlaceFn)(*(void ***)button)[1])(button, 0, x, y);
}
static int CeButtonSize(void *button, int which) {      // 3 width, 4 height
    typedef int (__fastcall *SizeFn)(void *self, void *);
    return ((SizeFn)(*(void ***)button)[which])(button, 0);
}

static void CeExtraGone(CeAnswers &a) {
    for (int k = 0; k < CE_EXTRA_ANSWERS; ++k) {
        if (!a.extra[k]) continue;
        ((CeControlFn)(size_t)gEvAt[EV_REMOVE_CONTROL])(a.dialog, 0, a.extra[k]);
        typedef void *(__fastcall *DeleteFn)(void *self, void *, int free);
        ((DeleteFn)(*(void ***)a.extra[k])[0])(a.extra[k], 0, 0);
        free(a.extra[k]);
        a.extra[k] = 0;
    }
}

// A click (message 8, param the button's id).
static bool __fastcall CeAnswerMessage(void *dialog, void *, int message, long param) {
    CeAnswers &a = *gCeAnswers;
    if (message != 8 || a.pick >= 0 || param < 2) return a.message(dialog, 0, message, param);
    int pick = -1;
    if (param < 2 + CE_POPUP_CHOICES) pick = (int)param - 2;
    else if (param >= CE_ANSWER_ID && param < CE_ANSWER_ID + CE_EXTRA_ANSWERS) pick = CE_POPUP_CHOICES + (int)param - CE_ANSWER_ID;
    if (pick < 0 || pick >= a.count) return a.message(dialog, 0, message, param);
    a.pick = pick;
    if (a.count <= CE_POPUP_CHOICES) return a.message(dialog, 0, message, param);
    for (int k = 0; k < CE_EXTRA_ANSWERS; ++k)       // deleted once the popup is over: this may be one's own click
        if (a.extra[k]) ((CeControlFn)(size_t)gEvAt[EV_REMOVE_CONTROL])(dialog, 0, a.extra[k]);
    a.message(dialog, 0, 8, 2);
    return a.message(dialog, 0, 8, 1);
}

// Asked once a frame: is the dialog over. The keys are looked at here, outside its drawing and its messages.
static bool __fastcall CeAnswerDone(void *dialog, void *) {
    CeAnswers &a = *gCeAnswers;
    int pressed = -1;
    for (int k = 0; k < 11; ++k) {
        const bool now = CeAnswerKey(k);
        if (now && !a.down[k] && pressed < 0) pressed = k;
        a.down[k] = now;
    }
    const bool asking = a.count > 0 && a.pick < 0;
    if (pressed >= 9 && !asking) a.message(dialog, 0, 8, 1);
    else if (pressed >= 0 && pressed < a.count && asking)
        CeAnswerMessage(dialog, 0, 8, pressed < CE_POPUP_CHOICES ? 2 + pressed : CE_ANSWER_ID + pressed - CE_POPUP_CHOICES);
    return a.done(dialog, 0);
}

// The dialog's buttons 1 to 4, measured; with `probe` that is all. Else answers 5 to 7 are made and all are placed.
// False: it is not shown.
static bool CeAnswersArrange(CeAnswers &a) {
    if (a.count <= CE_POPUP_CHOICES) return true;
    struct Node { void *control; Node *next; };
    void *own[CE_POPUP_CHOICES] = { 0 };
    int left = 64;
    for (Node *n = *(Node **)(*(char **)((char *)a.dialog + 4) + 0x18); n && left; n = n->next, --left) {
        const int id = *(int *)((char *)n->control + 4);
        if (id >= 2 && id < 2 + CE_POPUP_CHOICES) own[id - 2] = n->control;
    }
    for (int k = 0; k < CE_POPUP_CHOICES; ++k)
        if (!own[k]) return false;
    const int *first = CeButtonParts(own[0]), *last = CeButtonParts(own[CE_POPUP_CHOICES - 1]);
    const int height = CeButtonSize(own[0], 4), width = CeButtonSize(own[0], 3), top = first[3], bottom = last[3];
    void *font = (void *)(size_t)first[0x60 / 4], *grid = (void *)(size_t)first[0x3C / 4];
    if (height <= 0 || bottom <= top || !font || !grid) return false;
    a.top = top;
    a.height = height;
    a.step = (bottom - top) / (CE_POPUP_CHOICES - 1);
    a.panelTop = *(int *)((char *)a.dialog + CE_DIALOG_TOP);
    a.panelBottom = *(int *)((char *)a.dialog + CE_DIALOG_BOTTOM);
    a.fits = true;
    for (int k = 0; k < a.count; ++k)
        if (((CeWidthFn)(size_t)gEvAt[EV_TEXT_WIDTH])(font, 0, a.labels[k], 1.0f) > width - 2 * CE_LABEL_PAD) a.fits = false;
    if (a.probe || !a.fits || top != a.want) return false;
    if (a.panelTop < 0) return false;                                     // taller than the game's window
    for (int k = CE_POPUP_CHOICES; k < a.count; ++k) {
        void *memory = calloc(1, 0x40);                 // an ldwButton is 14h bytes
        void *button = memory ? ((CeButtonCtorFn)(size_t)gEvAt[EV_BUTTON])(memory, 0, CE_ANSWER_ID + k - CE_POPUP_CHOICES,
                                                                          grid, 0, 0, a.dialog, 0) : 0;
        if (!button) { CeExtraGone(a); return false; }
        a.extra[k - CE_POPUP_CHOICES] = button;
        ((CeControlFn)(size_t)gEvAt[EV_ADD_CONTROL])(a.dialog, 0, button);
        ((CeSetTextFn)(size_t)gEvAt[EV_BUTTON_TEXT])(button, 0, a.labels[k], (unsigned)first[0x64 / 4],
                                                    (unsigned)first[0x68 / 4], (unsigned)first[0x6C / 4], font);
    }
    const int x = first[2];
    for (int k = 0; k < a.count; ++k)
        CeButtonPlace(k < CE_POPUP_CHOICES ? own[k] : a.extra[k - CE_POPUP_CHOICES], x, a.from + k * a.close);
    return true;
}

static bool CeModalWrite(const unsigned char *bytes) {
    void *at = (void *)(size_t)gEvAt[EV_DO_MODAL];
    DWORD was = 0, again = 0;
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestModalLocked) return false;
#endif
    if (!VirtualProtect(at, 5, PAGE_EXECUTE_READWRITE, &was)) return false;
    memcpy(at, bytes, 5);
    VirtualProtect(at, 5, was, &again);
    FlushInstructionCache(GetCurrentProcess(), at, 5);
    return true;
}

// ldwDialog::DoModal, for the executable's own popup while CeAnswersShow runs it. Its start is put back first.
static int __fastcall CeAnswersModal(void *dialog, void *, void *scene, int flag) {
    CeModalWrite(gCeModalStart);
    CeAnswers &a = *gCeAnswers;
    const CeModalFn modal = (CeModalFn)(size_t)gEvAt[EV_DO_MODAL];
    a.dialog = dialog;
    a.seen = true;
    if (!CeAnswersArrange(a)) return 0;
    for (int k = 0; k < 11; ++k) a.down[k] = CeAnswerKey(k);
    a.table = *(void ***)dialog;
    a.message = (CeMessageFn)a.table[0x0C / 4];
    a.done = (CeDoneFn)a.table[0x28 / 4];
    a.table[0x0C / 4] = (void *)CeAnswerMessage;
    a.table[0x28 / 4] = (void *)CeAnswerDone;
    a.shown = true;
    const int said = modal(dialog, 0, scene, flag);
    a.table[0x0C / 4] = (void *)a.message;
    a.table[0x28 / 4] = (void *)a.done;
    CeExtraGone(a);
    return said;
}

// The executable's popup with CeAnswersModal at DoModal: what the popup said. When DoModal could not be changed, a popup
// with more answers than its own is not opened (it would show only the first four, and even while they are measured).
static int CeAnswersShow(CeAnswers &a, const VF2CustomEventsPopup &p) {
    const unsigned at = gEvAt[EV_DO_MODAL];
    unsigned char jump[5] = { 0xE9 };
    const unsigned far_ = (unsigned)(size_t)CeAnswersModal - (at + 5);
    memcpy(jump + 1, &far_, 4);
    memcpy(gCeModalStart, (const void *)(size_t)at, 5);
    a.pick = -1;
    a.seen = a.shown = a.fits = false;
    CeAnswers *outer = gCeAnswers;
    gCeAnswers = &a;
    const bool written = CeModalWrite(jump);
    const int said = written || a.count <= CE_POPUP_CHOICES ? gHost->popup(&p) : CE_UNANSWERED;
    if (written && !a.seen) CeModalWrite(gCeModalStart);
    gCeAnswers = outer;
    return said;
}

static bool CeAnswersReady() { return !gCeAnswers && gHost && gHost->version >= 3 && EvFindGroup(1); }

// Up to 4 answers: the executable's popup exactly as it is, with the keys.
static int CeAnswersKeys(const VF2CustomEventsPopup &p) {
    if (!CeAnswersReady()) return gHost->popup(&p);
    CeAnswers a;
    memset(&a, 0, sizeof(a));
    a.count = p.choices;
    a.labels = p.labels;
    return CeAnswersShow(a, p);
}

// What the popup measured with k empty lines after the text: the first answer's top (from the panel's top, as every
// button's place is), and the panel.
struct CeMeasure { int top, panelTop, panelBottom; };

// Where 5 to 7 answers go. The popup puts the first answer half a button under its text box, whose last k lines are the
// empty ones. Its panel only grows in steps, and what is on it stays in the panel's middle, so one line more moves the
// answers down by half a line until the panel grows; once the text is cut short (it scrolls) nothing moves any more.
// `m`: the measures for 0, 1, 2... empty lines, `n` of them. The answers are half a button apart as the popup's own four;
// when that is too tall, close together; then so close that only the see-through edges of their pictures (a sixth)
// overlap. The empty lines to use, -1 when they do not fit; `a.close` and `a.from` are set.
static int CeAnswersPlace(CeAnswers &a, const CeMeasure *m, int n) {
    int good = 1;                                        // how many of the measures show the whole text
    while (good < n && (m[good].panelBottom - m[good].panelTop > m[good - 1].panelBottom - m[good - 1].panelTop
                        || (m[good].panelTop == m[good - 1].panelTop && m[good].top > m[good - 1].top))) ++good;
    if (good < 2) return -1;                             // no room for one line more: the text itself may be cut
    int line = 0;                                        // a line's height: two lines more on the same panel
    for (int k = 2; k < good && !line; ++k)
        if (m[k].panelTop == m[k - 2].panelTop) line = m[k].top - m[k - 2].top;
    for (int k = 1; k < good && !line; ++k)
        if (m[k].panelTop == m[k - 1].panelTop) line = 2 * (m[k].top - m[k - 1].top);
    if (line <= 0) return -1;
    const int steps[3] = { a.step, a.height + CE_ANSWER_GAP, a.height * 5 / 6 };
    for (int s = 0; s < 3; ++s) {
        if (steps[s] <= 0 || (s && steps[s] >= steps[s - 1])) continue;
        const int tall = (a.count - 1) * steps[s] + a.height;
        for (int k = 0; k < good; ++k) {
            const int end = m[k].top - a.height / 2 - k * line, from = end + CE_TEXT_GAP;
            const int room = m[k].panelBottom - m[k].panelTop - CE_PANEL_EDGE - from - tall;
            if (m[k].panelTop < 0 || room < 0) continue;
            const int most = a.height / 2 - CE_TEXT_GAP;
            a.close = steps[s];
            a.from = from + (room / 2 < most ? room / 2 : most > 0 ? most : 0);
            a.want = m[k].top;
            return k;
        }
    }
    return -1;
}

// 5 to 7 answers in one popup. `p`: the question with the first four labels and no results. The answer, or
// CE_UNANSWERED, or CE_NOT_SHOWN when they do not fit (nothing was shown).
static int CeAnswersInOne(const VF2CustomEventsPopup &question, int count, const char *const *labels) {
    if (!CeAnswersReady()) return CE_NOT_SHOWN;
    CeAnswers a;
    memset(&a, 0, sizeof(a));
    a.count = count;
    a.labels = labels;
    // Measured, not shown, with one empty line more each time, until that changes nothing (the text is cut).
    const size_t n = strlen(question.text);
    char *text = (char *)malloc(n + CE_MOST_LINES + 1);
    if (!text) return CE_NOT_SHOWN;
    memcpy(text, question.text, n);
    memset(text + n, '\n', CE_MOST_LINES);
    VF2CustomEventsPopup p = question;
    p.text = text;
    CeMeasure m[CE_MOST_LINES + 1];
    int measured = 0;
    a.probe = true;
    while (measured <= CE_MOST_LINES) {
        text[n + (size_t)measured] = 0;
        CeAnswersShow(a, p);
        if (measured < CE_MOST_LINES) text[n + (size_t)measured] = '\n';
        if (!a.seen || !a.fits) { free(text); return CE_NOT_SHOWN; }
        const CeMeasure now = { a.top, a.panelTop, a.panelBottom };
        m[measured++] = now;
        if (measured > 1 && now.top <= m[measured - 2].top && now.panelTop >= m[measured - 2].panelTop) break;
    }
    a.probe = false;
    int said = CE_NOT_SHOWN;
    const int lines = CeAnswersPlace(a, m, measured);
    if (lines >= 0) {
        text[n + (size_t)lines] = 0;
        CeAnswersShow(a, p);
        if (a.shown) said = a.pick >= 0 ? a.pick : CE_UNANSWERED;
    }
    free(text);
    return said;
}
