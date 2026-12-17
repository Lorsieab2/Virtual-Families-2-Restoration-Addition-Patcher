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

/* The wide long-path form of `path` (`len` characters) in `out` (`room` characters, the nul included):
   "\\?\C:\..." (or "\\?\UNC\server\share\..."), never ending in a backslash; a path already in that form ("\\?\" or
   "\\.\") or not a whole one (no drive or server) converted as it is. Its length; 0 when it cannot be made (does not
   fit or does not convert). */
static __inline unsigned vf2_long_form(const char *path, unsigned len, wchar_t *out, unsigned room) {
    unsigned at = 0, skip = 0, i;
    int got, slash0, slash1, drive;
    if (len == 0 || room < 16) return 0;
    slash0 = path[0] == '\\' || path[0] == '/';
    slash1 = len > 1 && (path[1] == '\\' || path[1] == '/');
    drive = len > 2 && ((path[0] >= 'A' && path[0] <= 'Z') || (path[0] >= 'a' && path[0] <= 'z')) &&
            path[1] == ':' && (path[2] == '\\' || path[2] == '/');
    if (len > 3 && slash0 && slash1 && (path[2] == '?' || path[2] == '.') && (path[3] == '\\' || path[3] == '/')) {
        /* already "\\?\..." or "\\.\...": as it is */
    } else if (slash0 && slash1) {                      /* \\server\share -> \\?\UNC\server\share */
        static const wchar_t unc[] = L"\\\\?\\UNC";
        for (; unc[at]; ++at) out[at] = unc[at];
        skip = 1;
    } else if (drive) {
        static const wchar_t whole[] = L"\\\\?\\";
        for (; whole[at]; ++at) out[at] = whole[at];
    }
    got = MultiByteToWideChar(CP_ACP, 0, path + skip, (int)(len - skip), out + at, (int)(room - at - 1));
    if (got <= 0) return 0;
    for (i = at; i < at + (unsigned)got; ++i)
        if (out[i] == L'/') out[i] = L'\\';             /* the long form takes only backslashes */
    at += (unsigned)got;
    while (at > 7 && out[at - 1] == L'\\') --at;        /* "...\Save 1\" is "...\Save 1" */
    out[at] = 0;
    return at;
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
