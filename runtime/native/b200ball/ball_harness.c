/* ball_harness.exe -- runs the REAL compiled vf2ball_b200_test.dll's two functions with stand-ins for the game.

     ball_harness.exe <vf2ball_b200_test.dll>

   The stand-ins are what the B200 executable has (runtime/b200_ball_sites.py): GetCategoryItemCount and
   GetCategoryItem (thiscall; __fastcall with edx unused has the same frame) each start with a call of the
   executable's VF2GetExpandedFleaMarketCount / Item through a pointer (the displacement the DLL replaces) and return
   its answer unless it is -1; on -1 the game's own body answers: the Flea Market (category 0Fh) lists the 5 goods the
   game picked, any other page its own rows. The executable's functions answer the Flea Market with all 36 goods while
   `expanded` is 1 (the "All 36 Flea Market goods" byte) and -1 otherwise. The harness points both calls at the DLL's
   BallCount / BallItem, as the DLL's two writes do, and asks every row the store would ask.
   Prints "OK <checks>" or the first failed check, and exits 0 only when every check passed. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>

#define FLEA 0x0F
#define BALL 3

typedef int (__cdecl *CountCallFn)(void *, int);
typedef int (__cdecl *ItemCallFn)(void *, int, int);
static CountCallFn countCall;   /* the head's call: the executable's function, or the DLL's */
static ItemCallFn itemCall;
static int expanded;
static int goods[36];
static int stock[5] = { 40, 41, 42, 43, 44 };
static int countCalls, itemCalls;

static int __cdecl ExpandedCount(void *inventory, int category) {
    (void)inventory;
    ++countCalls;
    return category == FLEA && expanded ? 36 : -1;
}
static int __cdecl ExpandedItem(void *inventory, int category, int index) {
    (void)inventory;
    ++itemCalls;
    if (category != FLEA || !expanded) return -1;
    return index >= 0 && index < 36 ? goods[index] : 0;
}
static int __fastcall GameCount(void *inventory, void *unused, int category) {
    int r;
    (void)unused;
    r = countCall(inventory, category);
    if (r != -1) return r;
    return category == FLEA ? 5 : 7;
}
static int __fastcall GameItem(void *inventory, void *unused, int category, int index) {
    int r;
    (void)unused;
    r = itemCall(inventory, category, index);
    if (r != -1) return r;
    if (category == FLEA) return index >= 0 && index < 5 ? stock[index] : 0;
    return 100 + index;
}

static int checks, failed;
static void check(int ok, const char *what) {
    ++checks;
    if (!ok && !failed) { printf("FAIL %s\n", what); failed = 1; }
}

int main(int argc, char **argv) {
    typedef void (__cdecl *SetGameFn)(unsigned, unsigned, unsigned, unsigned, unsigned *);
    typedef unsigned (__cdecl *AddrFn)(void);
    typedef const char *(__cdecl *TextFn)(void);
    HMODULE dll;
    SetGameFn setGame;
    AddrFn count, item;
    TextFn text;
    unsigned record[4];
    volatile unsigned *status;
    int inventory = 0, i, e;
    if (argc != 2) { printf("usage: ball_harness <vf2ball_b200_test.dll>\n"); return 2; }
    dll = LoadLibraryA(argv[1]);
    if (!dll) { printf("FAIL the DLL does not load\n"); return 1; }
    setGame = (SetGameFn)GetProcAddress(dll, "B200Ball_TestSetGame");
    count = (AddrFn)GetProcAddress(dll, "B200Ball_TestCount");
    item = (AddrFn)GetProcAddress(dll, "B200Ball_TestItem");
    text = (TextFn)GetProcAddress(dll, "B200Ball_TestText");
    status = (volatile unsigned *)GetProcAddress(dll, "B200Ball_Status");
    if (!setGame || !count || !item || !text || !status) { printf("FAIL the test entry points are missing\n"); return 1; }
    for (i = 0; i < 36; ++i) goods[i] = 200 + i;
    record[0] = 0x39B; record[1] = 0; record[2] = 0; record[3] = 0;
    setGame((unsigned)&GameCount, (unsigned)&GameItem, (unsigned)&ExpandedCount, (unsigned)&ExpandedItem, record);
    check(status[0] == 0x4C423242u, "the status magic");

    /* the executable unchanged: no Ball */
    countCall = ExpandedCount;
    itemCall = ExpandedItem;
    expanded = 1;
    check(GameCount(&inventory, 0, FLEA) == 36, "the executable's own count (all 36)");
    check(GameItem(&inventory, 0, FLEA, 0) == 200, "the executable's own row 0");

    /* the DLL's two writes */
    countCall = (CountCallFn)count();
    itemCall = (ItemCallFn)item();
    for (e = 1; e >= 0; --e) {
        int own = e ? 36 : 5;
        int *rows = e ? goods : stock;
        expanded = e;
        check(GameCount(&inventory, 0, FLEA) == own + 1, "the Flea Market count is its own plus the Ball");
        check(GameItem(&inventory, 0, FLEA, 0) == BALL, "row 0 is the Ball");
        for (i = 0; i < own; ++i)
            check(GameItem(&inventory, 0, FLEA, i + 1) == rows[i], "row n + 1 is the page's own row n");
        check(GameItem(&inventory, 0, FLEA, own + 1) == 0, "the row after the last is empty");
        check(GameItem(&inventory, 0, FLEA, -1) == 0, "a negative row is empty");
        check(GameCount(&inventory, 0, 0x0D) == 7, "another page's count is unchanged");
        check(GameItem(&inventory, 0, 0x0D, 0) == 100 && GameItem(&inventory, 0, 0x0D, 5) == 105,
              "another page's rows are unchanged");
        check(GameCount(&inventory, 0, 0x0E) == 7, "the Food and Medicine page is unchanged");
    }

    /* the Ball's text in line 39Bh's override (no vf2tr_b200.dll here: the English) */
    check(record[3] != 0 && strcmp((const char *)record[3], text()) == 0, "line 39Bh shows the Ball's text");
    check(record[3] != 0 && strcmp((const char *)record[3], "A bouncy red ball. Drag it out of the tray and let go to throw it; click it to pick it up "
                         "again. It never wears out.") == 0, "the Ball's English");
    check(record[0] == 0x39B && record[1] == 0 && record[2] == 0, "nothing else of the record is written");
    check(status[8] == 1, "the text is set once while it stays");
    record[3] = 0;                                  /* the string manager (or another DLL) put its own */
    GameItem(&inventory, 0, FLEA, 0);
    check(record[3] != 0 && status[8] == 2, "the text is set again after another changed it");
    check(status[6] > 0 && status[7] > 0, "the counters count");
    check(countCalls > 0 && itemCalls > 0, "the executable's functions are still asked");

    /* no record found: the row is still the Ball, nothing is written */
    setGame((unsigned)&GameCount, (unsigned)&GameItem, (unsigned)&ExpandedCount, (unsigned)&ExpandedItem, 0);
    check(GameItem(&inventory, 0, FLEA, 0) == BALL, "the Ball without its record");

    if (failed) return 1;
    printf("OK %d\n", checks);
    return 0;
}
