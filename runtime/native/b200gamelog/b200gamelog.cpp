// vf2gamelog_b200.dll -- "Keep the Game's Own Log (ldwLog.txt)", the companion DLL for the B200 Virtual Families 2
// executable. One feature, one DLL.
//
// A port of the Virtual Families 1 Fun Patcher's vf1gamelog.dll (its native/vf1gamelog/vf1gamelog.c), itself the
// Virtual Villagers Fun Patcher's "VVFP Game Log.dll" (native/vvfp_game_log/vvfp_game_log.c, v1.35.101): the same
// LDW engine log writer, the same replacement, nothing Villagers-only.
//
// WHAT THE GAME HAS.  Virtual Families 2 links the LDW engine's log writer, ldwLog::WriteLine (ldwLog.obj,
// ?WriteLine@ldwLog@@QAAXPBDZZ: __cdecl, the log object, a format and its values). It prints "<asctime>: <line>\n"
// to Documents\LDW\<executable name>\ldwLog.txt (ldwGameState::MakePath: SHGetSpecialFolderPath(CSIDL_PERSONAL) +
// "\LDW\" + the module's file name cut at its first dot -- the folder the saves are in). It has no on/off switch
// and its seven calls (ldwFontImpl::Load, the ldwImageImpl and ldwSoundFx constructors, theStringManagerImpl's
// constructor twice, theMainScene::UpdateScene and CVillagerPlans::AbortPlans) are all live, but the game keeps
// the log in a way that makes it next to useless:
//   * the file is opened "wt" ("at" only when the log's append byte +0Ch is set, which its constructor clears and
//     nothing sets), so the first line of every run ERASES what the previous runs wrote;
//   * it is written through a C-library buffer, so a line is lost if the game is killed or crashes;
//   * the file is only created when something is written.
//
// WHAT THIS DOES.  The executable's Time Controls wrapper on theGame::Init's first call (theGameState::Get, before
// the string manager, the fonts and the first picture are loaded) loads this DLL first of all companion DLLs while
// the Keep the Game's Own Log byte (.vf2glog) is 1, and calls B200GameLog_Startup with a host table that holds the
// address of the game's own ldwLog::WriteLine (the executable takes it from the linker, so this DLL holds no game
// address). Installing is: vf2gamelog.ini says KeepGameLog=1; the host table is the one this DLL knows; the address
// is inside the executable's image, in committed executable memory, and the function's first 37 bytes are
// WriteLine's own (WRITER_STOCK, the relocated fields wildcards); then its first instruction is replaced by a jump
// to write_line() below: jmp write_line; nop over push ebp; mov ebp, esp; sub esp, 30h, which nothing branches into.
// write_line takes the same arguments and writes the same "<asctime>: <line>" text with CR-LF line ends, but:
//   * appends, so every run's lines are kept, and marks the start of each run with one line of its own
//     ("---- Game started ----"), which also makes the file appear the first time the game is opened;
//   * writes each line to the file at once (no buffer), so the log can be read while the game runs and survives a
//     crash;
//   * writes a line that exactly repeats the one before it only once a minute, followed by how many times it
//     repeated;
//   * writes at most RATE_LINES lines a minute, then one line saying how many it left out;
//   * starts a new file when ldwLog.txt reaches ROLL_BYTES (4 MiB): the full file is renamed "ldwLog <n>.txt" (n one
//     more than the highest already there) and kept; nothing is ever deleted.
// Any check that fails installs nothing: the game's own writer then runs as before. Nothing here reads or writes the
// game's data or calls a game routine. vf2gamelog.log, beside the DLL, gets one line at start-up: installed, or why
// not. runtime/native/b200gamelog/game_log_harness.cpp (tests/test_b200_game_log.py) runs every rule above.
#ifndef _CRT_SECURE_NO_WARNINGS
#define _CRT_SECURE_NO_WARNINGS
#endif
#include <windows.h>
#include <shlobj.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#define ROLL_BYTES (4u * 1024u * 1024u)
#define REPEAT_SECONDS 60
#define RATE_SECONDS 60
#define RATE_LINES 1000u
#define LINE_CHARS 2048
#define SITE_LENGTH 6
#define STOCK_LENGTH 37

// ---- The host table (the executable's VF2GameLogHost, work/patch_mobile_furniture_pack.py) ----------------------

#define HOST_MAGIC 0x474C4656u      // 'VFLG' little-endian: V, F, L, G
#define HOST_VERSION 1u
struct GameLogHost {
    unsigned magic;
    unsigned version;
    unsigned size;
    void *writeLine;                // ldwLog::WriteLine, the game's own
};

// ---- The game's writer ------------------------------------------------------------------------------------------

// ldwLog::WriteLine's first 37 bytes in the B200 ldwLog.obj; 0 in WRITER_WILD = a relocated field (the security
// cookie's address at +07h, the "at" string's at +17h), any value.
//   55              push ebp
//   8B EC           mov ebp, esp
//   83 EC 30        sub esp, 30h
//   A1 xxxxxxxx     mov eax, [___security_cookie]
//   33 C5           xor eax, ebp
//   89 45 FC        mov [ebp-4], eax
//   53              push ebx
//   8B 5D 08        mov ebx, [ebp+8]          the log object
//   56 57           push esi; push edi
//   BF xxxxxxxx     mov edi, offset "at"
//   8B 33           mov esi, [ebx]            its impl
//   83 3E 00        cmp dword ptr [esi], 0    no FILE yet
//   75 3A           jne +3Ah
//   8B 46 08        mov eax, [esi+8]          a path set by SetLogFilePath
static const unsigned char WRITER_STOCK[STOCK_LENGTH] = {
    0x55, 0x8B, 0xEC, 0x83, 0xEC, 0x30, 0xA1, 0x00, 0x00, 0x00, 0x00, 0x33, 0xC5, 0x89, 0x45, 0xFC, 0x53, 0x8B, 0x5D,
    0x08, 0x56, 0x57, 0xBF, 0x00, 0x00, 0x00, 0x00, 0x8B, 0x33, 0x83, 0x3E, 0x00, 0x75, 0x3A, 0x8B, 0x46, 0x08};
static const unsigned char WRITER_WILD[STOCK_LENGTH] = {
    0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};

// ---- State --------------------------------------------------------------------------------------------------------

static CRITICAL_SECTION lock;
static int lock_ready;
static HMODULE this_module;
static wchar_t folder[MAX_PATH];             // Documents\LDW\<exe name>
static int folder_state;                     // 0 unknown, 1 known, -1 none
static HANDLE file = INVALID_HANDLE_VALUE;
static unsigned int file_size;
static char last_line[LINE_CHARS];           // the last line written (text only)
static int have_last;
static ULONGLONG last_written;               // seconds (see seconds_now)
static unsigned int repeats;                 // repeats of last_line not yet written
static ULONGLONG rate_start;
static unsigned int rate_count;
static unsigned int rate_dropped;

// The clock: the computer's local time for the stamp (as the game's own asctime() stamp); seconds since Windows
// started for the repeat and rate windows. The harness replaces both.
static void real_local_time(SYSTEMTIME *now) {
    GetLocalTime(now);
}

static ULONGLONG real_seconds(void) {
    return GetTickCount64() / 1000u;
}

static void (*local_time)(SYSTEMTIME *) = real_local_time;
static ULONGLONG (*seconds_now)(void) = real_seconds;

// ---- Text ---------------------------------------------------------------------------------------------------------

static int wlen(const wchar_t *s) {
    int n = 0;
    while (s[n] != 0) {
        ++n;
    }
    return n;
}

// Append `src` to `dst` (capacity MAX_PATH); 0 when it would not fit.
static int wappend(wchar_t *dst, const wchar_t *src) {
    int n = wlen(dst), i = 0;
    while (src[i] != 0) {
        if (n + 1 >= MAX_PATH) {
            return 0;
        }
        dst[n++] = src[i++];
    }
    dst[n] = 0;
    return 1;
}

static int wappend_number(wchar_t *dst, unsigned int value) {
    wchar_t digits[12];
    int n = 11;
    digits[n] = 0;
    do {
        digits[--n] = (wchar_t)(L'0' + value % 10);
        value /= 10;
    } while (value != 0);
    return wappend(dst, digits + n);
}

// "Mon Sep 28 23:27:56 2026": asctime()'s text without its newline (the game's writer cuts it the same way).
static unsigned int stamp_text(char *out) {
    static const char DAYS[] = "SunMonTueWedThuFriSat";
    static const char MONTHS[] = "JanFebMarAprMayJunJulAugSepOctNovDec";
    SYSTEMTIME now;
    unsigned int n = 0, i, year;
    local_time(&now);
    for (i = 0; i < 3; ++i) out[n++] = DAYS[(now.wDayOfWeek % 7) * 3 + i];
    out[n++] = ' ';
    for (i = 0; i < 3; ++i) out[n++] = MONTHS[((now.wMonth + 11) % 12) * 3 + i];
    out[n++] = ' ';
    out[n++] = now.wDay >= 10 ? (char)('0' + now.wDay / 10 % 10) : ' ';
    out[n++] = (char)('0' + now.wDay % 10);
    out[n++] = ' ';
    out[n++] = (char)('0' + now.wHour / 10 % 10);
    out[n++] = (char)('0' + now.wHour % 10);
    out[n++] = ':';
    out[n++] = (char)('0' + now.wMinute / 10 % 10);
    out[n++] = (char)('0' + now.wMinute % 10);
    out[n++] = ':';
    out[n++] = (char)('0' + now.wSecond / 10 % 10);
    out[n++] = (char)('0' + now.wSecond % 10);
    out[n++] = ' ';
    year = now.wYear;
    out[n++] = (char)('0' + year / 1000 % 10);
    out[n++] = (char)('0' + year / 100 % 10);
    out[n++] = (char)('0' + year / 10 % 10);
    out[n++] = (char)('0' + year % 10);
    return n;
}

// ---- The file -----------------------------------------------------------------------------------------------------

// Documents\LDW\<exe name, cut at its first dot> -- the game's own folder for ldwLog.txt (ldwGameState::MakePath),
// created as the game creates it.
static int resolve_folder(void) {
    wchar_t docs[MAX_PATH], exe[MAX_PATH];
    wchar_t *base;
    DWORD n;
    int i;
    if (folder_state != 0) {
        return folder_state == 1;
    }
    folder_state = -1;
    if (!SHGetSpecialFolderPathW(NULL, docs, CSIDL_PERSONAL, TRUE)) {
        return 0;
    }
    n = GetModuleFileNameW(NULL, exe, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) {
        return 0;
    }
    base = exe;
    for (i = 0; exe[i] != 0; ++i) {
        if (exe[i] == L'\\') {
            base = exe + i + 1;
        }
    }
    for (i = 0; base[i] != 0; ++i) {
        if (base[i] == L'.') {
            base[i] = 0;
            break;
        }
    }
    if (base[0] == 0 || wlen(docs) + wlen(base) + 40 >= MAX_PATH) {
        return 0;
    }
    folder[0] = 0;
    wappend(folder, docs);
    wappend(folder, L"\\LDW");
    CreateDirectoryW(folder, NULL);
    wappend(folder, L"\\");
    wappend(folder, base);
    CreateDirectoryW(folder, NULL);
    folder_state = 1;
    return 1;
}

static int log_path(wchar_t *out) {
    out[0] = 0;
    return wappend(out, folder) && wappend(out, L"\\ldwLog.txt");
}

static int open_file(void) {
    wchar_t path[MAX_PATH];
    LARGE_INTEGER size;
    if (file != INVALID_HANDLE_VALUE) {
        return 1;
    }
    if (!resolve_folder() || !log_path(path)) {
        return 0;
    }
    file = CreateFileW(path, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                       NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) {
        return 0;
    }
    if (!GetFileSizeEx(file, &size)) {
        size.QuadPart = 0;
    }
    file_size = size.QuadPart > (LONGLONG)MAXDWORD ? MAXDWORD : (unsigned int)size.QuadPart;
    return 1;
}

// The highest n of an existing "ldwLog <n>.txt", or 0.
static unsigned int highest_rolled(void) {
    wchar_t pattern[MAX_PATH];
    WIN32_FIND_DATAW found;
    HANDLE h;
    unsigned int best = 0;
    pattern[0] = 0;
    if (!wappend(pattern, folder) || !wappend(pattern, L"\\ldwLog *.txt")) {
        return 0;
    }
    h = FindFirstFileW(pattern, &found);
    if (h == INVALID_HANDLE_VALUE) {
        return 0;
    }
    do {
        const wchar_t *p = found.cFileName + 7;     // after "ldwLog "
        unsigned int n = 0;
        int digits = 0;
        if (found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
            continue;
        }
        while (*p >= L'0' && *p <= L'9' && digits < 9) {
            n = n * 10 + (unsigned int)(*p - L'0');
            ++p;
            ++digits;
        }
        if (digits > 0 && (p[0] == L'.') && (p[1] | 0x20) == L't' && (p[2] | 0x20) == L'x'
            && (p[3] | 0x20) == L't' && p[4] == 0 && n > best) {
            best = n;
        }
    } while (FindNextFileW(h, &found));
    FindClose(h);
    return best;
}

// Rename the full ldwLog.txt to "ldwLog <n>.txt" and start a new one. 0 when it could not be moved; the caller then
// writes nothing, so the file never grows past the cap.
static int roll(void) {
    wchar_t from[MAX_PATH], to[MAX_PATH];
    if (file != INVALID_HANDLE_VALUE) {
        CloseHandle(file);
        file = INVALID_HANDLE_VALUE;
    }
    to[0] = 0;
    if (!log_path(from) || !wappend(to, folder) || !wappend(to, L"\\ldwLog ")
        || !wappend_number(to, highest_rolled() + 1) || !wappend(to, L".txt")) {
        return 0;
    }
    if (!MoveFileW(from, to)) {
        return 0;
    }
    return open_file();
}

// Append `text` (already CR-LF), rolling first when it would pass the cap.
static void append(const char *text, unsigned int length) {
    DWORD written;
    if (!open_file()) {
        return;
    }
    if (file_size > 0 && file_size + length > ROLL_BYTES && !roll()) {
        return;
    }
    if (WriteFile(file, text, length, &written, NULL)) {
        file_size += written;
    }
}

// "<asctime>: <text>" with every '\n' written as CR-LF (the game opens the file in text mode) and a CR-LF at the
// end, as the game's writer and its NewLine do.
static void write_stamped(const char *text) {
    char out[LINE_CHARS * 2 + 64];
    unsigned int n = stamp_text(out);
    unsigned int i;
    out[n++] = ':';
    out[n++] = ' ';
    for (i = 0; text[i] != 0 && n + 4 < sizeof out; ++i) {
        if (text[i] == '\n') {
            out[n++] = '\r';
        }
        out[n++] = text[i];
    }
    out[n++] = '\r';
    out[n++] = '\n';
    append(out, n);
}

static void flush_repeats(void) {
    char text[96];
    if (repeats > 0) {
        _snprintf(text, sizeof text, "(the line above was repeated %u more time%s)",
                  repeats, repeats == 1 ? "" : "s");
        text[sizeof text - 1] = 0;
        write_stamped(text);
        repeats = 0;
    }
}

// One line from the game (text without the time stamp).
static void log_line(const char *text) {
    ULONGLONG now = seconds_now();
    char note[128];
    if (have_last && strcmp(text, last_line) == 0 && now - last_written < REPEAT_SECONDS) {
        ++repeats;
        return;
    }
    if (rate_count == 0 || now - rate_start >= RATE_SECONDS) {
        if (rate_dropped > 0) {
            flush_repeats();
            _snprintf(note, sizeof note,
                      "(%u more line%s left out: the game wrote more than %u lines in a minute)",
                      rate_dropped, rate_dropped == 1 ? " was" : "s were", RATE_LINES);
            note[sizeof note - 1] = 0;
            write_stamped(note);
            rate_dropped = 0;
        }
        rate_start = now;
        rate_count = 0;
    }
    // Every line written counts toward the minute's RATE_LINES: the repeat count written before this line too, so
    // repeated pairs (A, A, B, B, ...) cannot write two lines for one.
    unsigned int need = repeats > 0 ? 2u : 1u;
    if (rate_count + need > RATE_LINES) {
        ++rate_dropped;
        have_last = 0;
        return;
    }
    rate_count += need;
    flush_repeats();
    write_stamped(text);
    strncpy(last_line, text, sizeof last_line - 1);
    last_line[sizeof last_line - 1] = 0;
    have_last = 1;
    last_written = now;
}

// The format with its values; a value the format could not read keeps the format.
static void format_line(char *text, const char *format, va_list values) {
    __try {
        _vsnprintf(text, LINE_CHARS, format, values);
        text[LINE_CHARS - 1] = 0;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        strncpy(text, format, LINE_CHARS - 1);
        text[LINE_CHARS - 1] = 0;
    }
}

static void log_locked(const char *text) {
    EnterCriticalSection(&lock);
    __try {
        log_line(text);
    } __finally {
        LeaveCriticalSection(&lock);
    }
}

// ---- The game's writer, replaced ----------------------------------------------------------------------------------

// Same arguments as ldwLog::WriteLine (cdecl: the log object, the format and its values); the log object is not
// used. Runs on the game's thread.
static void __cdecl write_line(void *log, const char *format, ...) {
    char text[LINE_CHARS];
    va_list values;
    (void)log;
    if (!lock_ready || format == NULL) {
        return;
    }
    va_start(values, format);
    format_line(text, format, values);
    va_end(values);
    log_locked(text);
}

// ---- Installing ---------------------------------------------------------------------------------------------------

static int in_image(UINT_PTR va, size_t length) {
    HMODULE exe = GetModuleHandleW(NULL);
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)exe;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)((const unsigned char *)exe + dos->e_lfanew);
    UINT_PTR base = (UINT_PTR)exe;
    return va >= base && va + length <= base + nt->OptionalHeader.SizeOfImage;
}

static int code_is(UINT_PTR va) {
    MEMORY_BASIC_INFORMATION info;
    const unsigned char *where = (const unsigned char *)va;
    if (VirtualQuery(where, &info, sizeof(info)) != sizeof(info)
        || info.State != MEM_COMMIT
        || !(info.Protect & (PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY))
        || (UINT_PTR)info.BaseAddress + info.RegionSize < va + STOCK_LENGTH) {
        return 0;
    }
    for (int k = 0; k < STOCK_LENGTH; ++k) {
        if (!WRITER_WILD[k] && where[k] != WRITER_STOCK[k]) {
            return 0;
        }
    }
    return 1;
}

// jmp write_line; nop -- the writer's first three instructions (push ebp; mov ebp, esp; sub esp, 30h), which
// nothing branches into.
static void site_bytes(UINT_PTR va, unsigned char *out) {
    unsigned int rel = (unsigned int)((UINT_PTR)write_line - (va + 5));
    out[0] = 0xE9;
    memcpy(out + 1, &rel, 4);
    out[5] = 0x90;
}

static int write_code(UINT_PTR at, const unsigned char *bytes, int n) {
    DWORD old, ignored;
    int k;
    if (!VirtualProtect((void *)at, (SIZE_T)n, PAGE_EXECUTE_READWRITE, &old)) return 0;
    for (k = 0; k < n; ++k) ((volatile unsigned char *)at)[k] = bytes[k];
    VirtualProtect((void *)at, (SIZE_T)n, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)at, (SIZE_T)n);
    return 1;
}

static int install_state;   // 0 untried, 1 installed, -1 refused

static int install(UINT_PTR va) {
    unsigned char bytes[SITE_LENGTH];
    if (install_state != 0) {
        return install_state == 1;
    }
    install_state = -1;
    if (!code_is(va)) {
        return 0;
    }
    site_bytes(va, bytes);
    if (!write_code(va, bytes, SITE_LENGTH)) {
        return 0;
    }
    install_state = 1;
    return 1;
}

// ---- The setting and the start-up line ----------------------------------------------------------------------------

// A path beside this DLL (the Virtual Families 2 Patcher Files folder); 0 when it would not fit.
static int beside_dll(const wchar_t *name, wchar_t *out) {
    DWORD n = GetModuleFileNameW(this_module, out, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return 0;
    while (n > 0 && out[n - 1] != L'\\') --n;
    if (n == 0) return 0;
    out[n] = 0;
    return wappend(out, name);
}

static int setting_on(void) {
    wchar_t path[MAX_PATH];
    return beside_dll(L"vf2gamelog.ini", path) && GetPrivateProfileIntW(L"Patches", L"KeepGameLog", 0, path) == 1;
}

// vf2gamelog.log: one line, rewritten at every start (installed, or why not).
static void note(const char *text) {
    wchar_t path[MAX_PATH];
    if (!beside_dll(L"vf2gamelog.log", path)) return;
    HANDLE h = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD written;
    WriteFile(h, text, (DWORD)strlen(text), &written, NULL);
    WriteFile(h, "\r\n", 2, &written, NULL);
    CloseHandle(h);
}

// Called once by the executable's loader as the game opens (theGame::Init's first call, before any other companion
// DLL): arm the writer, then mark the start of this run (which also creates the file). 1 when installed.
extern "C" __declspec(dllexport) int __cdecl B200GameLog_Startup(const GameLogHost *host) {
    if (!lock_ready) {
        InitializeCriticalSection(&lock);
        lock_ready = 1;
    }
    if (install_state == 1) {
        return 1;
    }
    if (!setting_on()) {
        note("Keep the Game's Own Log is off (vf2gamelog.ini): the game's own writer runs");
        return 0;
    }
    if (!host || host->magic != HOST_MAGIC || host->version != HOST_VERSION || host->size < sizeof(GameLogHost)
        || !host->writeLine || !in_image((UINT_PTR)host->writeLine, STOCK_LENGTH)) {
        note("the executable's host table is not one this DLL knows: installing nothing");
        return 0;
    }
    if (!install((UINT_PTR)host->writeLine)) {
        note("ldwLog::WriteLine is not the B200 writer this DLL knows: installing nothing");
        return 0;
    }
    note("Keep the Game's Own Log installed");
    EnterCriticalSection(&lock);
    write_stamped("---- Game started ----");
    LeaveCriticalSection(&lock);
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    if (reason == DLL_PROCESS_ATTACH) {
        this_module = instance;
        DisableThreadLibraryCalls(instance);
    } else if (reason == DLL_PROCESS_DETACH && reserved != NULL && lock_ready
               && repeats > 0 && file != INVALID_HANDLE_VALUE) {
        // The game is closing: write the count of a repeated last line, when the lock is free.
        if (TryEnterCriticalSection(&lock)) {
            flush_repeats();
            LeaveCriticalSection(&lock);
        }
    }
    return TRUE;
}
