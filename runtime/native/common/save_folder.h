/* save_folder.h -- the one native answer to "where does this copy of Virtual Families 2 keep its saves".

   The owner (2026-12-11, all patchers): "Custom Save Folder Location for each of the games or all of them. The
   default location = Documents\LDW\(Game Name) but I would like players to have the ability to select their own
   locations." The player picks a folder in the patcher; the game then makes its usual LDW\<game name> folders inside
   it (pick D:\My Saves: the saves go to D:\My Saves\LDW\<game name>). Only the "Documents" part changes. Each patched
   copy keeps its own choice; with none, it is the stock Documents. Saves are never moved by this code.

   The Virtual Families 1 patcher's native/common/save_folder.h, with this game's provider DLL.

   THE CHOICE FILE (written by the patcher, src/vf2_save_folder.py, the Virtual Villagers patcher's format):
     "<the game folder>\Virtual Families 2 Patcher Files\Save Folder.txt", UTF-8 (a byte-order mark is skipped),
     key=value lines, ';' lines are comments:
       version=1
       folder=D:\My Saves\LDW\Virtual Families 2 - Modded B212
     `folder` is the fully resolved save folder: the picked folder + \LDW\ + the game's name. Empty, a missing file,
     another version, or a folder not of that shape means the default.

   WHO USES WHAT:
     vf2savefolder_b200.dll (runtime/native/b200savefolder), which the executable's loader starts first of all the
     companion DLLs, reads the choice once at start and points the game's own SHGetSpecialFolderPathA(CSIDL_PERSONAL)
     at the picked folder, so the game's ldwGameState::MakePath and everything built on it (the saves, ldwLog.txt,
     every companion that asks the game for a save path) follow. It exports what it did as B200SaveFolder_SaveRoot.
     Every DLL that finds the save folder itself calls vf_save_folder_w() below, which asks vf2savefolder_b200.dll;
     with no such DLL in the process (a test harness, an older build), it is the stock Documents. Nothing else may
     build the path (tests/test_vf2_save_folder.py checks that no other native source asks Windows for Documents).

   The game's name is the executable's file name cut at its FIRST dot, as MakePath cuts it. */
#pragma once

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <shlobj.h>
#pragma comment(lib, "shell32.lib")   /* SHGetSpecialFolderPathW: the stock Documents folder */

#define VF_SAVE_CHOICE_FILE L"Save Folder.txt"
#ifndef VF_SAVE_PROVIDER_DLL   /* a test harness names itself (NULL: the harness executable exports the function) */
#define VF_SAVE_PROVIDER_DLL L"vf2savefolder_b200.dll"
#endif
#define VF_SAVE_PROVIDER_EXPORT "B200SaveFolder_SaveRoot"

/* static __inline: a DLL that uses only some of these gets no unused-function warning (/W4 /WX). */
#define VF_SAVE_API static __inline

typedef int (__cdecl *vf_save_root_fn)(wchar_t *out, int cap);

VF_SAVE_API int vf_save_wlen(const wchar_t *s) {
    int n = 0;
    while (s[n] != 0) {
        ++n;
    }
    return n;
}

/* `out` = `a` + `b` (cap in characters). 0 when it does not fit. `out` may be `a`. */
VF_SAVE_API int vf_save_join(wchar_t *out, int cap, const wchar_t *a, const wchar_t *b) {
    int na = vf_save_wlen(a), nb = vf_save_wlen(b), i;
    if (na + nb + 1 > cap) {
        return 0;
    }
    for (i = 0; i < na; ++i) {
        out[i] = a[i];
    }
    for (i = 0; i < nb; ++i) {
        out[na + i] = b[i];
    }
    out[na + nb] = 0;
    return 1;
}

/* The game's name: this process's executable file name, cut at its FIRST dot (the game's MakePath). */
VF_SAVE_API int vf_save_exe_stem(wchar_t *out, int cap) {
    wchar_t exe[MAX_PATH];
    const wchar_t *name = exe;
    DWORD n = GetModuleFileNameW(NULL, exe, MAX_PATH);
    int i, k = 0;
    if (n == 0 || n >= MAX_PATH) {
        return 0;
    }
    for (i = 0; exe[i] != 0; ++i) {
        if (exe[i] == L'\\' || exe[i] == L'/') {
            name = exe + i + 1;
        }
    }
    for (i = 0; name[i] != 0 && name[i] != L'.'; ++i) {
        if (k + 1 >= cap) {
            return 0;
        }
        out[k++] = name[i];
    }
    out[k] = 0;
    return k > 0;
}

VF_SAVE_API int vf_save_lower(wchar_t c) {
    return c >= L'A' && c <= L'Z' ? c - L'A' + L'a' : c;
}

/* Reads the choice file at `path`. 1: a folder is chosen, and `root` is the picked folder (the one that holds LDW);
   0: the default (no file, an empty folder=, another version, or anything this build does not understand). */
VF_SAVE_API int vf_save_choice_root(const wchar_t *path, wchar_t *root, int cap) {
    static char raw[8192];
    wchar_t folder[1024];
    DWORD got = 0;
    HANDLE h;
    char *p, *end;
    int version = 0, have = 0, n, i, cut, slashes;
    root[0] = 0;
    h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL, OPEN_EXISTING,
                    FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) {
        return 0;
    }
    if (!ReadFile(h, raw, sizeof raw - 1, &got, NULL)) {
        got = 0;
    }
    CloseHandle(h);
    raw[got] = 0;
    p = raw;
    if (got >= 3 && (unsigned char)p[0] == 0xEF && (unsigned char)p[1] == 0xBB && (unsigned char)p[2] == 0xBF) {
        p += 3;
    }
    folder[0] = 0;
    while (*p) {
        char *line = p, *eq, *value, *vend;
        while (*p && *p != '\n') {
            ++p;
        }
        end = p;
        if (*p) {
            ++p;
        }
        while (end > line && (end[-1] == '\r' || end[-1] == ' ' || end[-1] == '\t')) {
            --end;
        }
        while (line < end && (*line == ' ' || *line == '\t')) {
            ++line;
        }
        if (line == end || *line == ';') {
            continue;
        }
        for (eq = line; eq < end && *eq != '='; ++eq) {
        }
        if (eq == end) {
            continue;
        }
        vend = eq;
        while (vend > line && (vend[-1] == ' ' || vend[-1] == '\t')) {
            --vend;
        }
        value = eq + 1;
        while (value < end && (*value == ' ' || *value == '\t')) {
            ++value;
        }
        if (vend - line == 7 && CompareStringA(LOCALE_INVARIANT, NORM_IGNORECASE, line, 7, "version", 7) == CSTR_EQUAL) {
            version = (int)(end - value) == 1 && *value == '1' ? 1 : -1;
        } else if (vend - line == 6 &&
                   CompareStringA(LOCALE_INVARIANT, NORM_IGNORECASE, line, 6, "folder", 6) == CSTR_EQUAL) {
            if (end == value) {
                folder[0] = 0;
                have = 0;
                continue;
            }
            n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value, (int)(end - value), folder, 1023);
            if (n <= 0) {
                return 0;
            }
            folder[n] = 0;
            have = 1;
        }
    }
    if (version != 1 || !have) {
        return 0;
    }
    n = vf_save_wlen(folder);
    while (n > 3 && (folder[n - 1] == L'\\' || folder[n - 1] == L'/')) {
        folder[--n] = 0;
    }
    /* absolute: "X:\..." or "\\server\share\..." */
    if (!((n > 3 && folder[1] == L':' && (folder[2] == L'\\' || folder[2] == L'/')) ||
          (n > 2 && folder[0] == L'\\' && folder[1] == L'\\'))) {
        return 0;
    }
    /* "<root>\LDW\<name>": the root is what is left after the last two parts, and the next to last is LDW. */
    slashes = 0;
    cut = -1;
    for (i = n - 1; i >= 0; --i) {
        if (folder[i] == L'\\' || folder[i] == L'/') {
            if (++slashes == 2) {
                cut = i;
                break;
            }
        }
    }
    if (cut < 2 || n - cut < 6 || vf_save_lower(folder[cut + 1]) != L'l' || vf_save_lower(folder[cut + 2]) != L'd' ||
        vf_save_lower(folder[cut + 3]) != L'w' || (folder[cut + 4] != L'\\' && folder[cut + 4] != L'/')) {
        return 0;
    }
    if (cut + 2 > cap) {
        return 0;
    }
    for (i = 0; i < cut; ++i) {
        root[i] = folder[i];
    }
    root[cut] = 0;
    if (cut == 2 && root[1] == L':') {   /* a drive root: "D:" -> "D:\" */
        root[2] = L'\\';
        root[3] = 0;
    }
    return 1;
}

/* The folder that holds this copy's LDW folder: the one vf2savefolder_b200.dll pointed the game at (a picked folder),
   else the stock Documents. 0 when neither can be told. */
VF_SAVE_API int vf_save_root_w(wchar_t *out, int cap) {
    HMODULE provider = GetModuleHandleW(VF_SAVE_PROVIDER_DLL);
    wchar_t docs[MAX_PATH];
    if (provider != NULL) {
        vf_save_root_fn root = (vf_save_root_fn)(void *)GetProcAddress(provider, VF_SAVE_PROVIDER_EXPORT);
        if (root != NULL && root(out, cap) > 0) {
            return 1;
        }
    }
    if (!SHGetSpecialFolderPathW(NULL, docs, CSIDL_PERSONAL, TRUE)) {
        return 0;
    }
    return vf_save_join(out, cap, docs, L"");
}

/* This copy's save folder, "<root>\LDW\<the game's name>", the folder the game itself saves in. Made (with its
   parents) when `make`. 0 when it cannot be told or does not fit. */
VF_SAVE_API int vf_save_folder_w(wchar_t *out, int cap, int make) {
    wchar_t root[MAX_PATH], stem[MAX_PATH], ldw[MAX_PATH + 8];
    int n;
    if (!vf_save_root_w(root, MAX_PATH) || !vf_save_exe_stem(stem, MAX_PATH)) {
        return 0;
    }
    n = vf_save_wlen(root);
    if (!vf_save_join(ldw, MAX_PATH + 8, root, n > 0 && root[n - 1] == L'\\' ? L"LDW" : L"\\LDW")) {
        return 0;
    }
    if (make) {
        CreateDirectoryW(root, NULL);
        CreateDirectoryW(ldw, NULL);
    }
    if (!vf_save_join(out, cap, ldw, L"\\") || !vf_save_join(out, cap, out, stem)) {
        return 0;
    }
    if (make) {
        CreateDirectoryW(out, NULL);
    }
    return 1;
}
