// The Family History DLL's own source, run on real files without the game (tests/test_b200_history_files.py): a
// household, a Family Tree and a game state in memory stand in for the game's, and each step calls the function the
// hook calls. `b200_history_harness <save folder>\ <step>...`.
#define B200HISTORY_TEST
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <string.h>
static const char *TestDenied;           // the end of a path whose attributes cannot be read (access denied)
static DWORD WINAPI TestAttributes(const wchar_t *path) {
    size_t n = wcslen(path), m = TestDenied ? strlen(TestDenied) : 0;
    bool denied = m && n >= m;
    for (size_t i = 0; denied && i < m; ++i) denied = path[n - m + i] == (wchar_t)TestDenied[i];
    if (!denied) return GetFileAttributesW(path);
    SetLastError(ERROR_ACCESS_DENIED);
    return INVALID_FILE_ATTRIBUTES;
}
#define GetFileAttributesW TestAttributes
#include "../../runtime/native/b200history/b200history.cpp"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned char TestManager[HIST_VILLAGER_ARRAY_OFFSET + HIST_HOUSEHOLD_SLOTS * HIST_VILLAGER_STRIDE];
static unsigned char TestTree[0x10000], TestState[0x26000];
static unsigned char *TestStatePointer = TestState;
static char TestFolder[MAX_PATH], TestSave[MAX_PATH];
static int TestClock;

static const char *__fastcall TestPath(void *, void *, int slot) {
    sprintf_s(TestSave, "%sVirtual Families 2%d.ldw", TestFolder, slot);
    return TestSave;
}
static void *TestVtable[] = { 0, 0, 0, (void *)&TestPath };
static void *__cdecl TestStrings() { return 0; }
static const char *__stdcall TestString(int id) { return id == (int)HIST_STR_FEMALE ? "Female" : "Male"; }
static void __fastcall TestStartOver(void *, void *) {}
static int __fastcall TestSeconds(void *, void *) { return TestClock; }

static void Put(unsigned char *p, unsigned off, int value) { *(int *)(p + off) = value; }

// Household slot `s` is `name`: at home, `age` years old, health 100.
static void Person_(int s, const char *name, int sex, int age) {
    unsigned char *v = Villager(s);
    Zero(v, HIST_VILLAGER_STRIDE);
    v[HIST_VILLAGER_ACTIVE] = 1;
    strncpy_s((char *)v + HIST_VILLAGER_NAME, 25, name, _TRUNCATE);
    Put(v, HIST_VILLAGER_GENDER, sex);
    Put(v, HIST_VILLAGER_AGE, age * (int)HIST_UNITS_PER_YEAR);
    Put(v, HIST_VILLAGER_HEALTH, 100);
}

static Person Of(int s) { Person p; Capture(Villager(s), p); return p; }

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    strcpy_s(TestFolder, argv[1]);
    *(void ***)TestState = TestVtable;
    Put(TestState, HIST_GAME_STATE_SLOT, 1);
    strcpy_s((char *)TestState + HIST_GAME_STATE_NICKNAME, HIST_GAME_STATE_NICKNAME_LEN, "Fam");
    Put(TestTree, HIST_TREE_GENERATIONS_FIELD, 1);
    SITE(VILLAGER_MANAGER) = (unsigned)TestManager;
    SITE(FAMILY_TREE) = (unsigned)TestTree;
    SITE(GAME_STATE_INSTANCE) = (unsigned)&TestStatePointer;
    SITE(SM_GET) = (unsigned)&TestStrings;
    SITE(SM_GET_STRING) = (unsigned)&TestString;
    DailySecondsFn = (SecondsFn)(void *)&TestSeconds;
    for (int i = 2; i < argc; ++i) {
        const char *step = argv[i];
        #define NEXT (i + 1 < argc ? argv[++i] : "")
        #define NUMBER atoi(NEXT)
        if (!strcmp(step, "person")) {                         // slot name sex age
            int s = NUMBER;
            const char *name = NEXT;
            int sex = NUMBER;
            Person_(s, name, sex, NUMBER);
        } else if (!strcmp(step, "marry")) {                   // slot (the one of the family) slot (the one who joins)
            Person a = Of(NUMBER);
            OnMarriage(a, Of(NUMBER), Generations());
        } else if (!strcmp(step, "rename")) {                  // slot name
            int s = NUMBER;
            const char *name = NEXT;
            OnRename(Of(s), name);
            strncpy_s((char *)Villager(s) + HIST_VILLAGER_NAME, 25, name, _TRUNCATE);
        } else if (!strcmp(step, "divorce")) {                 // slot
            OnDivorce(Villager(NUMBER));
        } else if (!strcmp(step, "record")) {                  // kind lines (| ends each)
            static char lines[4096];
            const char *kind = NEXT;
            strcpy_s(lines, NEXT);
            for (char *c = lines; *c; ++c) if (*c == '|') *c = '\n';
            Write(1, kind, lines);
        } else if (!strcmp(step, "evict")) {
            OnEvict();
        } else if (!strcmp(step, "startover")) {
            NextStartOver = (ThisVoidFn)(void *)&TestStartOver;
            StartOverHook(TestState, 0);
        } else if (!strcmp(step, "found")) {                   // slot: a new family's founder
            OnGeneration(Villager(NUMBER), true, false);
        } else if (!strcmp(step, "lock")) {                    // path: another program lets nobody read it
            if (CreateFileA(NEXT, GENERIC_READ, FILE_SHARE_WRITE, 0, OPEN_EXISTING, 0, 0) == INVALID_HANDLE_VALUE) return 4;
        } else if (!strcmp(step, "denied")) {                  // the end of a path
            TestDenied = NEXT;
        } else if (!strcmp(step, "health")) {                  // slot value: everyday life
            int s = NUMBER;
            Put(Villager(s), HIST_VILLAGER_HEALTH, NUMBER);
            DailyLook();
        } else if (!strcmp(step, "set")) {                     // slot value: a feature whose own record says so
            int s = NUMBER, was = I32(Villager(s), HIST_VILLAGER_HEALTH), now = NUMBER;
            Put(Villager(s), HIST_VILLAGER_HEALTH, now);
            DailyFeature(s, false, true, was, now);
        } else if (!strcmp(step, "save")) {                    // the game day
            TestClock = NUMBER * (int)kDailySeconds;
            DailySaved(1);
        } else if (!strcmp(step, "load")) {
            DailyLoaded(1);
        } else if (!strcmp(step, "known")) {
            printf("known %d health %d\n", Daily.known ? 1 : 0, Daily.e[NUMBER].health);
        } else if (!strcmp(step, "logname")) {
            char out[64] = "";
            int n = B200History_LogName(NEXT, out, sizeof(out));
            printf("logname %d %s\n", n, out);
        } else if (!strcmp(step, "off")) {                     // the setting off: no site was ever found
            Zero(Sites, sizeof(Sites));
        } else if (!strcmp(step, "sizes")) {
            printf("sizes %u %u %u\n", (unsigned)sizeof(DailyHeader), (unsigned)sizeof(DailyEntry),
                   (unsigned)HIST_HOUSEHOLD_SLOTS);
        } else {
            printf("? %s\n", step);
            return 3;
        }
    }
    return 0;
}
