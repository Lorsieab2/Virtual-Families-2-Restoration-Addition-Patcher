/* long_path.h -- every DLL's file call on a save's path, past MAX_PATH too: the one shared long-path helper (#781's
   LongPath, b200history.cpp, made common).

   The game builds a save's path as an ANSI string (MakeGameStatePath, in the ANSI code page), and the DLLs build their
   sidecar, backup, temporary and log paths from it. A save folder deep enough puts those files past MAX_PATH (260),
   where every ANSI file call fails: before this header the files were never written there, and nothing was logged.

   Each vf2_long_* call below takes the ANSI path as the DLL built it:
     * shorter than VF2_LONG_FROM bytes (MAX_PATH - 12, the ANSI CreateDirectory's own limit): the very ANSI call the
       DLL made before, unchanged (the same function, the same arguments);
     * that long or longer: the wide call on the path's "\\?\" long form (vf2_long_form): "\\?\C:\...", or
       "\\?\UNC\server\share\..." for "\\server\share\...", converted from the ANSI code page (CP_ACP) exactly as the
       ANSI call converts it, every "/" made "\" (the long form takes only backslashes), and never ending in "\".
       The long form is taken literally by Windows, so it is made from the path's full form (GetFullPathNameW), as
       the ANSI call resolves the path itself: "." and ".." taken out, a name's trailing dots and spaces dropped.
       A path that is not a whole one (no drive or server) is converted as it is.
   When even the long form cannot be made (it does not convert, or does not fit VF2_LONG_ROOM), the call fails with
   ERROR_FILENAME_EXCED_RANGE, as the ANSI call would: the caller's own failure path (keep the data, log) follows.
   Nothing else differs: the same flags (replace-existing, write-through), the same sharing, the same answers. */
#pragma once

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#define VF2_LONG_FROM 248       /* MAX_PATH - 12: a path of this many bytes or more goes by its long form */
/* the wide characters of one long form: a save's path (under MAX_PATH) with the deepest folders and helper names the
   DLLs add, and room to spare */
#define VF2_LONG_ROOM 768

static __inline unsigned vf2_long_len(const char *s) {
    unsigned n = 0;
    while (s[n]) ++n;
    return n;
}

/* The long form of the whole wide path `plain` (a drive's "C:\..." or a server's "\\server\share\...", every "/"
   already "\"): Windows' own full form of it (GetFullPathNameW: "." and ".." taken out, a name's trailing dots and
   spaces dropped, as an ANSI or short wide call resolves the path) after "\\?\" (or "\\?\UNC" in place of the first
   backslash of "\\server"), never ending in a backslash (a drive's root keeps its own). Its length in `out` (`room`
   characters, the nul included); 0 when it cannot be made. */
static __inline unsigned vf2_long_whole(const wchar_t *plain, wchar_t *out, unsigned room) {
    static const wchar_t whole[] = L"\\\\?\\", unc[] = L"\\\\?\\UNC";
    wchar_t full[VF2_LONG_ROOM];
    const wchar_t *prefix = whole;
    unsigned at = 0, skip = 0, i;
    DWORD n = GetFullPathNameW(plain, VF2_LONG_ROOM, full, 0);
    if (n == 0 || n >= VF2_LONG_ROOM) return 0;
    if (n > 1 && full[0] == L'\\' && full[1] == L'\\') { prefix = unc; skip = 1; }    /* \\server -> \\?\UNC\server */
    for (; prefix[at]; ++at) out[at] = prefix[at];
    if (at + (n - skip) + 1 > room) return 0;
    for (i = skip; i < n; ++i) out[at++] = full[i];
    while (at > 7 && out[at - 1] == L'\\') --at;        /* "...\Save 1\" is "...\Save 1" */
    out[at] = 0;
    return at;
}

/* Whether the wide path `p` is a whole one Windows can take literally once prefixed: "C:\" or "C:/" (a drive), or
   "\\server" (two slashes, not "\\?\" or "\\.\", already long forms). 1 a drive, 2 a server, 0 neither. */
static __inline int vf2_long_kind(const wchar_t *p, unsigned len) {
    int slash0 = len > 0 && (p[0] == L'\\' || p[0] == L'/'), slash1 = len > 1 && (p[1] == L'\\' || p[1] == L'/');
    if (slash0 && slash1)
        return len > 3 && (p[2] == L'?' || p[2] == L'.') && (p[3] == L'\\' || p[3] == L'/') ? 0 : 2;
    return len > 2 && ((p[0] >= L'A' && p[0] <= L'Z') || (p[0] >= L'a' && p[0] <= L'z')) && p[1] == L':' &&
           (p[2] == L'\\' || p[2] == L'/') ? 1 : 0;
}

/* The wide long-path form of `path` (`len` characters, the ANSI code page) in `out` (`room` characters, the nul
   included): "\\?\C:\..." (or "\\?\UNC\server\share\..."), made from the path's full form (vf2_long_whole), never
   ending in a backslash; a path already in that form ("\\?\" or "\\.\") or not a whole one (no drive or server)
   converted as it is. Its length; 0 when it cannot be made (does not fit or does not convert). */
static __inline unsigned vf2_long_form(const char *path, unsigned len, wchar_t *out, unsigned room) {
    wchar_t plain[VF2_LONG_ROOM];
    unsigned at, i;
    int got;
    if (len == 0 || room < 16) return 0;
    got = MultiByteToWideChar(CP_ACP, 0, path, (int)len, plain, VF2_LONG_ROOM - 1);
    if (got <= 0) return 0;
    for (i = 0; i < (unsigned)got; ++i)
        if (plain[i] == L'/') plain[i] = L'\\';         /* the long form takes only backslashes */
    plain[got] = 0;
    if (vf2_long_kind(plain, (unsigned)got)) return vf2_long_whole(plain, out, room);
    if ((unsigned)got + 1 > room) return 0;
    for (at = 0; at < (unsigned)got; ++at) out[at] = plain[at];
    while (at > 7 && out[at - 1] == L'\\') --at;        /* "...\Save 1\" is "...\Save 1" */
    out[at] = 0;
    return at;
}

/* A wide path (`path`, as a DLL built it) as the wide file calls take it, in `out` (`room` characters): shorter than
   VF2_LONG_FROM as it is, unchanged; longer, a whole one by its long form (vf2_long_whole), any other as it is. 0, with
   ERROR_FILENAME_EXCED_RANGE, when it does not fit or its long form cannot be made. */
static __inline int vf2_long_path_w(const wchar_t *path, wchar_t *out, unsigned room) {
    wchar_t plain[VF2_LONG_ROOM];
    unsigned n = 0, i;
    while (path[n]) ++n;
    if (n >= VF2_LONG_ROOM || n + 1 > room) { SetLastError(ERROR_FILENAME_EXCED_RANGE); return 0; }
    if (n < VF2_LONG_FROM || !vf2_long_kind(path, n)) {
        for (i = 0; i <= n; ++i) out[i] = path[i];
        return 1;
    }
    for (i = 0; i <= n; ++i) plain[i] = path[i] == L'/' ? L'\\' : path[i];
    if (vf2_long_whole(plain, out, room)) return 1;
    SetLastError(ERROR_FILENAME_EXCED_RANGE);
    return 0;
}

/* WriteFile of all `size` bytes of `data`, then FlushFileBuffers: TRUE when both did. Else FALSE, with `*error` the
   Windows error read at once (before CloseHandle or any other call can change GetLastError), or 0 for a short write
   (Windows said it wrote, but fewer bytes: `*written` says how many). */
static __inline BOOL vf2_long_write_all(HANDLE h, const void *data, DWORD size, DWORD *written, DWORD *error) {
    *written = 0;
    *error = 0;
    if (!WriteFile(h, data, size, written, 0)) { *error = GetLastError(); return FALSE; }
    if (*written != size) return FALSE;                 /* a short write: no Windows error to say */
    if (!FlushFileBuffers(h)) { *error = GetLastError(); return FALSE; }
    return TRUE;
}

/* A log's words for a write that failed, in `out` (`cap` >= 64): "Windows error <error>", or when there is none (a
   short write, vf2_long_write_all) "a short write, <written> of <size> bytes". */
static __inline const char *vf2_long_write_why(char *out, unsigned cap, DWORD error, DWORD written, DWORD size) {
    const char *words[3];
    DWORD values[2];
    unsigned at = 0, k, w, count;
    if (error) { words[0] = "Windows error "; values[0] = error; count = 1; }
    else { words[0] = "a short write, "; words[1] = " of "; words[2] = " bytes"; values[0] = written; values[1] = size;
           count = 2; }
    for (k = 0; k < count; ++k) {
        char digits[12];
        unsigned d = 0;
        DWORD v = values[k];
        for (w = 0; words[k][w] && at + 1 < cap; ++w) out[at++] = words[k][w];
        do { digits[d++] = (char)('0' + v % 10); v /= 10; } while (v);
        while (d && at + 1 < cap) out[at++] = digits[--d];
    }
    if (!error) for (w = 0; words[2][w] && at + 1 < cap; ++w) out[at++] = words[2][w];
    out[at] = 0;
    return out;
}

/* `s` (ASCII) added to the wide path `out` (`*n` characters, `room` in all); 0 when it does not fit. */
static __inline int vf2_long_ascii(wchar_t *out, unsigned room, unsigned *n, const char *s) {
    unsigned i;
    for (i = 0; s[i]; ++i) {
        if (*n + 1 >= room) return 0;
        out[(*n)++] = (wchar_t)(unsigned char)s[i];
    }
    out[*n] = 0;
    return 1;
}

/* Whether `path` goes by the ANSI call, as it is (shorter than VF2_LONG_FROM). */
static __inline int vf2_long_short(const char *path) { return vf2_long_len(path) < VF2_LONG_FROM; }

/* `path`'s long form into `wide` (VF2_LONG_ROOM); 0, with ERROR_FILENAME_EXCED_RANGE, when it cannot be made. */
static __inline int vf2_long_wide(const char *path, wchar_t *wide) {
    if (vf2_long_form(path, vf2_long_len(path), wide, VF2_LONG_ROOM)) return 1;
    SetLastError(ERROR_FILENAME_EXCED_RANGE);
    return 0;
}

static __inline HANDLE vf2_long_CreateFile(const char *path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES sa,
                                           DWORD disposition, DWORD flags, HANDLE model) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return CreateFileA(path, access, share, sa, disposition, flags, model);
    if (!vf2_long_wide(path, wide)) return INVALID_HANDLE_VALUE;
    return CreateFileW(wide, access, share, sa, disposition, flags, model);
}

/* Both paths short: MoveFileExA; else both by their long forms (MoveFileExW), the same flags. */
static __inline BOOL vf2_long_MoveFileEx(const char *from, const char *to, DWORD flags) {
    wchar_t wideFrom[VF2_LONG_ROOM], wideTo[VF2_LONG_ROOM];
    if (vf2_long_short(from) && vf2_long_short(to)) return MoveFileExA(from, to, flags);
    if (!vf2_long_wide(from, wideFrom) || !vf2_long_wide(to, wideTo)) return FALSE;
    return MoveFileExW(wideFrom, wideTo, flags);
}

static __inline BOOL vf2_long_DeleteFile(const char *path) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return DeleteFileA(path);
    if (!vf2_long_wide(path, wide)) return FALSE;
    return DeleteFileW(wide);
}

static __inline DWORD vf2_long_GetFileAttributes(const char *path) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return GetFileAttributesA(path);
    if (!vf2_long_wide(path, wide)) return INVALID_FILE_ATTRIBUTES;
    return GetFileAttributesW(wide);
}

/* A file's attributes, size and times in one call; nothing is opened. */
static __inline BOOL vf2_long_GetFileAttributesEx(const char *path, GET_FILEEX_INFO_LEVELS level,
                                                  void *data) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return GetFileAttributesExA(path, level, data);
    if (!vf2_long_wide(path, wide)) return FALSE;
    return GetFileAttributesExW(wide, level, data);
}

static __inline BOOL vf2_long_CreateDirectory(const char *path, LPSECURITY_ATTRIBUTES sa) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return CreateDirectoryA(path, sa);
    if (!vf2_long_wide(path, wide)) return FALSE;
    return CreateDirectoryW(wide, sa);
}

/* What FindFirstFile says of the exact path `path` (never a pattern): its attributes, the time it was last written
   and its reparse tag (dwReserved0), the search closed. FALSE, with GetLastError, when it is not found. */
static __inline BOOL vf2_long_find(const char *path, DWORD *attributes, FILETIME *written, DWORD *tag) {
    HANDLE h;
    if (vf2_long_short(path)) {
        WIN32_FIND_DATAA found;
        h = FindFirstFileA(path, &found);
        if (h == INVALID_HANDLE_VALUE) return FALSE;
        *attributes = found.dwFileAttributes;
        *written = found.ftLastWriteTime;
        *tag = found.dwReserved0;
    } else {
        WIN32_FIND_DATAW found;
        wchar_t wide[VF2_LONG_ROOM];
        if (!vf2_long_wide(path, wide)) return FALSE;
        h = FindFirstFileW(wide, &found);
        if (h == INVALID_HANDLE_VALUE) return FALSE;
        *attributes = found.dwFileAttributes;
        *written = found.ftLastWriteTime;
        *tag = found.dwReserved0;
    }
    FindClose(h);
    return TRUE;
}
