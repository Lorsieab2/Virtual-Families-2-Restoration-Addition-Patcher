// Runtime harness for vf2gamelog_b200.dll (runtime/native/b200gamelog), the Virtual Families 1 Fun Patcher's own
// harness (native/vf1gamelog/game_log_harness.c) on Virtual Families 2.
//
// Includes the companion's source whole and drives the replacement writer, write_line(), exactly as the game's call
// sites do (the log object, a format and its values), against a folder of its own under %TEMP% and a clock of its
// own -- never the player's Documents\LDW. tests/test_b200_game_log.py builds it (32-bit MSVC, /W4 /WX), copies it to
// a folder of its own and runs it there, and expects every check to pass:
//   the line format (asctime, ": ", CR-LF, a '\n' in the text as CR-LF);
//   lines kept across runs (append, never "wt");
//   an exact repeat written once a minute with its count;
//   the per-minute cap and its note;
//   the roll-over at 4 MiB to "ldwLog <n>.txt" after the highest n;
//   a value the format cannot read keeps the format, never faults;
//   the install refuses code whose writer bytes differ, takes any value in the relocated fields, and writes
//   jmp write_line; nop over matching bytes;
//   B200GameLog_Startup refuses a missing or off ini, a host table it does not know and an address outside the
//   executable, and with all of them right installs over the writer in this executable's own image and writes
//   "---- Game started ----".
#define _CRT_SECURE_NO_WARNINGS
#include "b200gamelog.cpp"

#include <stdlib.h>

static int checks, failures;
static ULONGLONG fake_now = 1000000;   // seconds since Windows started
static SYSTEMTIME fake_date = {2026, 9, 1, 28, 23, 27, 56, 0};   // Mon Sep 28 23:27:56 2026

static ULONGLONG fake_seconds(void) {
    return fake_now;
}

static void fake_local_time(SYSTEMTIME *now) {
    *now = fake_date;
}

static void check(int ok, const char *what) {
    ++checks;
    if (ok) {
        printf("  ok %s\n", what);
    } else {
        ++failures;
        printf("  FAIL %s\n", what);
    }
}

static wchar_t root[MAX_PATH];

static void path_of(const wchar_t *name, wchar_t *out) {
    _snwprintf(out, MAX_PATH, L"%ls\\%ls", folder, name);
    out[MAX_PATH - 1] = 0;
}

// The whole of a file in the folder, NUL-terminated (caller frees); NULL when absent.
static char *read_all(const wchar_t *name, long *size) {
    wchar_t path[MAX_PATH];
    FILE *f;
    char *data;
    long n;
    path_of(name, path);
    f = _wfopen(path, L"rb");
    if (f == NULL) {
        return NULL;
    }
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    data = (char *)malloc((size_t)n + 1);
    if (data == NULL) {
        fclose(f);
        return NULL;
    }
    n = (long)fread(data, 1, (size_t)n, f);
    data[n] = 0;
    fclose(f);
    if (size) *size = n;
    return data;
}

// What asctime() prints for the harness's date, without its newline.
static void stamp_of(char *out) {
    static const char *days[] = {"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"};
    static const char *months[] = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};
    sprintf(out, "%.3s %.3s%3d %.2d:%.2d:%.2d %d", days[fake_date.wDayOfWeek], months[fake_date.wMonth - 1],
            fake_date.wDay, fake_date.wHour, fake_date.wMinute, fake_date.wSecond, fake_date.wYear);
}

static int count_of(const char *hay, const char *needle) {
    int n = 0;
    const char *p = hay;
    if (hay == NULL) return -1;
    while ((p = strstr(p, needle)) != NULL) {
        ++n;
        p += strlen(needle);
    }
    return n;
}

static int has(const char *hay, const char *needle) {
    return hay != NULL && strstr(hay, needle) != NULL;
}

// A new run of the game: the process state starts over, the files stay.
static void new_run(void) {
    if (file != INVALID_HANDLE_VALUE) {
        CloseHandle(file);
        file = INVALID_HANDLE_VALUE;
    }
    file_size = 0;
    have_last = 0;
    last_line[0] = 0;
    repeats = 0;
    rate_start = 0;
    rate_count = 0;
    rate_dropped = 0;
}

static void remove_folder(void) {
    wchar_t pattern[MAX_PATH], path[MAX_PATH];
    WIN32_FIND_DATAW f;
    HANDLE h;
    new_run();
    _snwprintf(pattern, MAX_PATH, L"%ls\\*", folder);
    h = FindFirstFileW(pattern, &f);
    if (h != INVALID_HANDLE_VALUE) {
        do {
            if (f.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) continue;
            path_of(f.cFileName, path);
            DeleteFileW(path);
        } while (FindNextFileW(h, &f));
        FindClose(h);
    }
    RemoveDirectoryW(folder);
    RemoveDirectoryW(root);
}

// A stand-in for the game's ldwLog::WriteLine inside this executable's own image, in an executable section, with
// other values in the relocated fields than the obj's zeros.
#pragma section(".wltest", read, execute)
__declspec(allocate(".wltest")) static unsigned char image_writer[64] = {
    0x55, 0x8B, 0xEC, 0x83, 0xEC, 0x30, 0xA1, 0x04, 0xC6, 0x5A, 0x00, 0x33, 0xC5, 0x89, 0x45, 0xFC, 0x53, 0x8B, 0x5D,
    0x08, 0x56, 0x57, 0xBF, 0x60, 0x28, 0x5B, 0x00, 0x8B, 0x33, 0x83, 0x3E, 0x00, 0x75, 0x3A, 0x8B, 0x46, 0x08, 0xC3};

static void write_ini(const char *text) {
    wchar_t path[MAX_PATH];
    beside_dll(L"vf2gamelog.ini", path);
    FILE *f = _wfopen(path, L"wb");
    if (f) {
        fputs(text, f);
        fclose(f);
    }
}

int main(void) {
    wchar_t temp[MAX_PATH];
    char stamp[32], expect[512], *text;
    long size;
    int i;

    GetTempPathW(MAX_PATH, temp);
    _snwprintf(root, MAX_PATH, L"%lsvf2_game_log_harness_%lu", temp, GetCurrentProcessId());
    CreateDirectoryW(root, NULL);
    _snwprintf(folder, MAX_PATH, L"%ls\\Virtual Families 2", root);
    CreateDirectoryW(folder, NULL);
    folder_state = 1;                      // never the real Documents\LDW
    local_time = fake_local_time;
    seconds_now = fake_seconds;
    InitializeCriticalSection(&lock);
    lock_ready = 1;

    printf("== the line format ==\n");
    write_line(NULL, " Missing Graphic -> %s", "Images\\couch.png");
    write_line(NULL, "Font Image not found: %s\n", "SegoeUiBold18.png");
    write_line(NULL, "%s: %d", "a value", 42);
    text = read_all(L"ldwLog.txt", &size);
    stamp_of(stamp);
    _snprintf(expect, sizeof expect,
              "%s:  Missing Graphic -> Images\\couch.png\r\n"
              "%s: Font Image not found: SegoeUiBold18.png\r\n\r\n"
              "%s: a value: 42\r\n",
              stamp, stamp, stamp);
    check(text != NULL && strcmp(text, expect) == 0, "asctime stamp, the game's text, CR-LF, a newline in the text kept");
    free(text);
    {
        char out[64];
        unsigned int n;
        fake_date.wDay = 8;
        fake_date.wDayOfWeek = 2;
        n = stamp_text(out);
        out[n] = 0;
        stamp_of(stamp);
        check(strcmp(out, stamp) == 0 && strcmp(out, "Tue Sep  8 23:27:56 2026") == 0,
              "a one-digit day is padded with a space, as asctime does");
        fake_date.wDay = 28;
        fake_date.wDayOfWeek = 1;
    }

    printf("== lines are kept across runs ==\n");
    new_run();
    fake_now += 3600;
    write_line(NULL, "Seconds Timer out of bounds!");
    text = read_all(L"ldwLog.txt", &size);
    check(has(text, "Images\\couch.png") && has(text, "Seconds Timer out of bounds!"),
          "a new run appends; the earlier run's lines stay");
    free(text);

    printf("== an exact repeat ==\n");
    for (i = 0; i < 500; ++i) {
        write_line(NULL, "Seconds Timer out of bounds!");
    }
    text = read_all(L"ldwLog.txt", &size);
    check(count_of(text, "Seconds Timer out of bounds!") == 1, "500 repeats within a minute write nothing more");
    free(text);
    fake_now += REPEAT_SECONDS;
    write_line(NULL, "Seconds Timer out of bounds!");
    text = read_all(L"ldwLog.txt", &size);
    check(has(text, "(the line above was repeated 500 more times)\r\n")
          && count_of(text, "Seconds Timer out of bounds!") == 2, "after a minute: the count, then the line again");
    free(text);
    write_line(NULL, "Seconds Timer out of bounds!");
    write_line(NULL, "ldwSoundFx Missing File ->%s", "doorbell.ogg");
    text = read_all(L"ldwLog.txt", &size);
    check(has(text, "(the line above was repeated 1 more time)\r\n")
          && has(text, "ldwSoundFx Missing File ->doorbell.ogg\r\n"), "a different line writes the count first");
    free(text);

    printf("== the per-minute cap ==\n");
    new_run();
    fake_now += 3600;
    for (i = 0; i < (int)RATE_LINES + 250; ++i) {
        write_line(NULL, " Missing Graphic -> %s", i % 2 ? "a.png" : "b.png");
    }
    text = read_all(L"ldwLog.txt", &size);
    check(count_of(text, " Missing Graphic -> ") == (int)RATE_LINES + 1, "at most 1000 lines in a minute");
    free(text);
    fake_now += RATE_SECONDS;
    write_line(NULL, " Missing Graphic -> %s", "b.png");
    text = read_all(L"ldwLog.txt", &size);
    check(has(text, "(250 more lines were left out: the game wrote more than 1000 lines in a minute)\r\n")
          && count_of(text, " Missing Graphic -> ") == (int)RATE_LINES + 2,
          "the next minute says how many were left out, then goes on");
    free(text);

    printf("== repeats count toward the cap ==\n");
    {
        long size_now = 0;
        new_run();
        fake_now += 3600;
        text = read_all(L"ldwLog.txt", &size_now);
        int before_lines = count_of(text, "\r\n");
        free(text);
        for (i = 0; i < 1000; ++i) {                  // A, A, B, B, ... at one clock: a repeat count before each line
            const char *line = i % 2 ? "Seconds Timer out of bounds!" : " Missing Graphic -> a.png";
            write_line(NULL, line);
            write_line(NULL, line);
        }
        text = read_all(L"ldwLog.txt", &size_now);
        int written = count_of(text, "\r\n") - before_lines;
        free(text);
        check(written <= (int)RATE_LINES && written >= (int)RATE_LINES - 1, "repeated pairs write at most 1000 lines in a minute, repeat counts included");
        fake_now += RATE_SECONDS;
        write_line(NULL, "ldwSoundFx Missing File ->%s", "after.ogg");
        text = read_all(L"ldwLog.txt", &size_now);
        check(has(text, "lines were left out: the game wrote more than 1000 lines in a minute)\r\n")
              && has(text, "ldwSoundFx Missing File ->after.ogg\r\n"), "the next minute says how many were left out");
        free(text);
    }

    printf("== roll-over ==\n");
    {
        wchar_t path[MAX_PATH];
        FILE *f;
        static char block[65536];
        long before;
        new_run();
        memset(block, 'x', sizeof block);
        path_of(L"ldwLog 3.txt", path);           // an older roll-over: the next is 4
        f = _wfopen(path, L"wb");
        fputs("old\r\n", f);
        fclose(f);
        path_of(L"ldwLog - Copy.txt", path);      // the player's own copy: not a number
        f = _wfopen(path, L"wb");
        fclose(f);
        path_of(L"ldwLog.txt", path);
        f = _wfopen(path, L"ab");
        while (ftell(f) < (long)ROLL_BYTES - 50) {
            long left = (long)ROLL_BYTES - 50 - ftell(f);
            fwrite(block, 1, (size_t)(left < (long)sizeof block ? left : (long)sizeof block), f);
        }
        before = ftell(f);
        fclose(f);
        write_line(NULL, "ldwSoundFx Missing File ->%s and a line long enough to pass the cap", "doorbell.ogg");
        text = read_all(L"ldwLog 4.txt", &size);
        check(text != NULL && size == before, "the full file is kept whole as ldwLog 4.txt");
        free(text);
        text = read_all(L"ldwLog.txt", &size);
        stamp_of(stamp);
        _snprintf(expect, sizeof expect,
                  "%s: ldwSoundFx Missing File ->doorbell.ogg and a line long enough to pass the cap\r\n", stamp);
        check(text != NULL && strcmp(text, expect) == 0, "the new ldwLog.txt starts with the line that did not fit");
        free(text);
        text = read_all(L"ldwLog 3.txt", &size);
        check(text != NULL && strcmp(text, "old\r\n") == 0, "older roll-overs are never touched");
        free(text);
        text = read_all(L"ldwLog - Copy.txt", &size);
        check(text != NULL && size == 0, "a file named otherwise is never touched");
        free(text);
    }

    printf("== safety ==\n");
    write_line(NULL, "%s could not be read.", (const char *)(UINT_PTR)8);
    text = read_all(L"ldwLog.txt", &size);
    check(has(text, ": %s could not be read.\r\n"), "a value the format cannot read: the format is written, no fault");
    free(text);
    write_line(NULL, NULL);
    check(1, "a missing format is ignored");
    {
        // The install over code of our own: refused when a fixed byte differs, any value in a relocated field,
        // jmp write_line; nop when the rest matches.
        unsigned char *code = (unsigned char *)VirtualAlloc(NULL, 4096, MEM_COMMIT | MEM_RESERVE,
                                                            PAGE_EXECUTE_READWRITE);
        UINT_PTR va = (UINT_PTR)code;
        unsigned int rel;
        memcpy(code, WRITER_STOCK, STOCK_LENGTH);
        memcpy(code + 7, "\x04\xC6\x5A\x00", 4);      // the cookie's address, relocated
        memcpy(code + 23, "\x60\x28\x5B\x00", 4);     // "at", relocated
        code[33] = 0x38;                              // jne +38h: not this writer (Virtual Families 1's)
        check(install(va) == 0 && install_state == -1 && code[0] == 0x55 && code[33] == 0x38,
              "a writer whose bytes differ installs nothing and is left as it was");
        install_state = 0;
        code[33] = 0x3A;
        code[21] = 0x56;                              // push esi where push edi was: a fixed byte
        check(install(va) == 0 && code[0] == 0x55, "a fixed byte that differs anywhere in the 37 is refused");
        install_state = 0;
        code[21] = 0x57;
        check(install(va) == 1 && install_state == 1, "the B200 writer's bytes install, whatever the relocated fields");
        memcpy(&rel, code + 1, 4);
        check(code[0] == 0xE9 && code[5] == 0x90 && va + 5 + rel == (UINT_PTR)write_line
              && memcmp(code + 6, "\xA1\x04\xC6\x5A\x00", 5) == 0
              && memcmp(code + 11, WRITER_STOCK + 11, 12) == 0 && memcmp(code + 27, WRITER_STOCK + 27, 10) == 0,
              "the writer's first six bytes become jmp write_line; nop, the rest unchanged");
        check(install(va) == 1, "a second install writes nothing more");
        VirtualFree(code, 0, MEM_RELEASE);
    }

    printf("== B200GameLog_Startup ==\n");
    {
        GameLogHost host = {HOST_MAGIC, HOST_VERSION, sizeof(GameLogHost), image_writer};
        unsigned char before[64];
        memcpy(before, image_writer, sizeof before);
        install_state = 0;
        new_run();
        wchar_t ini[MAX_PATH];
        beside_dll(L"vf2gamelog.ini", ini);
        DeleteFileW(ini);
        check(B200GameLog_Startup(&host) == 0 && memcmp(image_writer, before, sizeof before) == 0,
              "no vf2gamelog.ini: nothing installed");
        write_ini("[Patches]\r\nKeepGameLog=0\r\n");
        check(B200GameLog_Startup(&host) == 0 && memcmp(image_writer, before, sizeof before) == 0,
              "KeepGameLog=0: nothing installed");
        write_ini("[Patches]\r\nKeepGameLog=1\r\n");
        GameLogHost wrong = host;
        wrong.magic ^= 1;
        check(B200GameLog_Startup(&wrong) == 0 && B200GameLog_Startup(NULL) == 0
              && memcmp(image_writer, before, sizeof before) == 0, "a host table it does not know: nothing installed");
        wrong = host;
        wrong.version = 2;
        check(B200GameLog_Startup(&wrong) == 0, "another host version: nothing installed");
        unsigned char *outside = (unsigned char *)VirtualAlloc(NULL, 4096, MEM_COMMIT | MEM_RESERVE,
                                                               PAGE_EXECUTE_READWRITE);
        memcpy(outside, image_writer, sizeof before);
        wrong = host;
        wrong.writeLine = outside;
        check(B200GameLog_Startup(&wrong) == 0 && outside[0] == 0x55 && install_state == 0,
              "an address outside the executable's image: nothing installed");
        VirtualFree(outside, 0, MEM_RELEASE);
        long old_size = 0;
        free(read_all(L"ldwLog.txt", &old_size));
        int started = B200GameLog_Startup(&host);
        const volatile unsigned char *live = image_writer;      // read the bytes as they are now
        unsigned int rel = live[1] | (unsigned)live[2] << 8 | (unsigned)live[3] << 16 | (unsigned)live[4] << 24;
        check(started == 1 && live[0] == 0xE9 && live[5] == 0x90 && (UINT_PTR)live + 5 + rel == (UINT_PTR)write_line,
              "the ini on, the host table right, the writer in the image: installed");
        text = read_all(L"ldwLog.txt", &size);
        stamp_of(stamp);
        _snprintf(expect, sizeof expect, "%s: ---- Game started ----\r\n", stamp);
        check(text != NULL && size > old_size && strcmp(text + old_size, expect) == 0,
              "the run's start is marked, after what the file already held");
        free(text);
        check(B200GameLog_Startup(&host) == 1, "a second Startup installs nothing more");
        wchar_t notepath[MAX_PATH];
        beside_dll(L"vf2gamelog.log", notepath);
        FILE *f = _wfopen(notepath, L"rb");
        char line[128] = {0};
        if (f) {
            fread(line, 1, sizeof line - 1, f);
            fclose(f);
        }
        check(strcmp(line, "Keep the Game's Own Log installed\r\n") == 0, "vf2gamelog.log says it is installed");
        DeleteFileW(ini);
        DeleteFileW(notepath);
    }

    remove_folder();
    printf("== %d check(s), %d failure(s) ==\n", checks, failures);
    return failures ? 1 : 0;
}
