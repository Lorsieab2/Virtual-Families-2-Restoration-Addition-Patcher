// vf2savefolder_b200.dll -- "Custom Save Folder", the companion DLL for the B200 Virtual Families 2 executable. One
// feature, one DLL.
//
// The owner (2026-12-11): "Custom Save Folder Location for each of the games or all of them. The default location =
// Documents\LDW\(Game Name) but I would like players to have the ability to select their own locations."
//
// The player picks a folder in the patcher (the Tools tab's Save Folder...; src/vf2_save_folder.py writes this copy's
// choice file, "Save Folder.txt" beside this DLL, and runtime/native/common/save_folder.h reads it). The game then
// keeps its usual LDW\<game name> folders inside the picked folder instead of inside Documents: only the "Documents"
// part changes. With nothing picked this installs nothing, and the game is exactly the stock game.
//
// A port of the Virtual Families 1 patcher's native/vf1fun/save_folder.inc (the same hook, the same rules).
//
// HOW: the game builds every save-folder path in one function, ldwGameState::MakePath: its exe name cut at the first
// dot, SHGetSpecialFolderPathA(CSIDL_PERSONAL) for Documents (its only call of it, and SHELL32's only import: checked
// on the B212 matrix executables), CreateDirectoryA of \LDW and of \LDW\<name>, and the file name. The saves
// (MakeGameStatePath, "%s%d.ldw"), ldwLog.txt and every companion that asks the game for a save path go through it,
// and the game calls it only when it opens one of those files (ldwLog opens its file at its first line). So this points
// the executable's own import of SHGetSpecialFolderPathA (its import table in memory, never the file) at a function
// that answers CSIDL_PERSONAL with the picked folder; every other question goes to Windows. The executable's loader
// (VF2GameStateGetAfterTimeControlsLoad, theGame::Init's first call) starts this DLL unconditionally, before every
// other companion DLL, so it is in place before anything finds or writes a save path; the patcher ships it with
// every patched executable, so a new choice never needs a new patch.
//
// The game's buffer is ANSI (char[MAX_PATH]). A picked folder whose name is not in the player's ANSI code page is
// handed to the game by its short (8.3) name, which Windows makes from the same folder; the patcher warns when a folder
// has neither (src/vf2_save_folder.py check_folder). Companions that use the wide API get the folder's full name from
// B200SaveFolder_SaveRoot (save_folder.h vf_save_root_w).
//
// A MISSING FOLDER at start is made again, with its parents, as the stock game makes Documents\LDW\<name> again on
// every save; and again on every save-folder question while the game runs. If it cannot be made at start (its drive is
// not there), the game uses Documents as the stock game does, and every companion follows (B200SaveFolder_SaveRoot
// answers 0). Existing saves are never moved, copied or deleted here. vf2savefolder.log, beside the DLL, gets one line
// at start-up: the folder the game was given, or why it is Documents.
#ifndef _CRT_SECURE_NO_WARNINGS
#define _CRT_SECURE_NO_WARNINGS
#endif
#include "../common/save_folder.h"
#include <string.h>

#pragma comment(lib, "kernel32.lib")

typedef BOOL (WINAPI *ShGetFolderPathAFn)(HWND owner, LPSTR path, int csidl, BOOL create);
static HMODULE this_module;              // NULL in the test harness: the harness executable's own folder
static ShGetFolderPathAFn gSaveShGetOriginal;
static wchar_t gSaveRootW[MAX_PATH];     // the picked folder, its full name ("" = Documents)
static char gSaveRootA[MAX_PATH];        // the same folder as the game is given it (ANSI, or its short name)
static int gSaveStarted;

// true when `w` converts to the ANSI code page exactly (no best-fit, no default character) into `out`.
static bool SaveFolderAnsi(const wchar_t *w, char *out, int cap) {
    BOOL lossy = FALSE;
    int n = WideCharToMultiByte(CP_ACP, WC_NO_BEST_FIT_CHARS, w, -1, out, cap, 0, &lossy);
    return n > 0 && !lossy;
}

static bool SaveFolderMake(const wchar_t *folder) {
    DWORD a = GetFileAttributesW(folder);
    if (a != INVALID_FILE_ATTRIBUTES)
        return (a & FILE_ATTRIBUTE_DIRECTORY) != 0;
    int r = SHCreateDirectoryExW(0, folder, 0);
    a = GetFileAttributesW(folder);
    return (r == ERROR_SUCCESS || r == ERROR_ALREADY_EXISTS || r == ERROR_FILE_EXISTS)
        && a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY) != 0;
}

static BOOL WINAPI SaveFolderShGet(HWND owner, LPSTR path, int csidl, BOOL create) {
    if (gSaveRootA[0] && path && (csidl & 0xFF) == CSIDL_PERSONAL) {
        SaveFolderMake(gSaveRootW);   // remade if it went missing, as the game remakes its LDW folders
        lstrcpynA(path, gSaveRootA, MAX_PATH);
        return TRUE;
    }
    return gSaveShGetOriginal(owner, path, csidl, create);
}

// The executable's import table entry for `dll`!`name`, or 0.
static void **SaveFolderImport(HMODULE module, const char *dll, const char *name) {
    const unsigned char *base = (const unsigned char *)module;
    const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    const IMAGE_DATA_DIRECTORY *dir = &nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!dir->VirtualAddress)
        return 0;
    for (const IMAGE_IMPORT_DESCRIPTOR *d = (const IMAGE_IMPORT_DESCRIPTOR *)(base + dir->VirtualAddress); d->Name; ++d) {
        if (lstrcmpiA((const char *)(base + d->Name), dll) != 0 || !d->OriginalFirstThunk)
            continue;
        const IMAGE_THUNK_DATA *names = (const IMAGE_THUNK_DATA *)(base + d->OriginalFirstThunk);
        IMAGE_THUNK_DATA *slots = (IMAGE_THUNK_DATA *)(base + d->FirstThunk);
        for (; names->u1.AddressOfData; ++names, ++slots) {
            if (!IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal)
                && lstrcmpA((const char *)((const IMAGE_IMPORT_BY_NAME *)(base + names->u1.AddressOfData))->Name, name) == 0)
                return (void **)&slots->u1.Function;
        }
    }
    return 0;
}

// A path beside this DLL (the Virtual Families 2 Patcher Files folder); false when it would not fit.
static bool BesideDll(const wchar_t *name, wchar_t *out) {
    DWORD n = GetModuleFileNameW(this_module, out, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return false;
    while (n > 0 && out[n - 1] != L'\\') --n;
    if (n == 0) return false;
    out[n] = 0;
    return vf_save_join(out, MAX_PATH, out, name) != 0;
}

// vf2savefolder.log: one line, rewritten at every start (the folder the game was given, or why it is Documents).
static void Note(const wchar_t *text, const wchar_t *folder) {
    wchar_t path[MAX_PATH], line[MAX_PATH * 2];
    char utf8[MAX_PATH * 6];
    if (!BesideDll(L"vf2savefolder.log", path)) return;
    if (!vf_save_join(line, MAX_PATH * 2, text, folder ? folder : L"")) return;
    int n = WideCharToMultiByte(CP_UTF8, 0, line, -1, utf8, (int)sizeof utf8, 0, 0);
    if (n <= 1) return;
    HANDLE h = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD written;
    WriteFile(h, utf8, (DWORD)(n - 1), &written, NULL);
    WriteFile(h, "\r\n", 2, &written, NULL);
    CloseHandle(h);
}

// Called once by the executable's loader, first of all the companion DLLs: this copy's choice file, read once (a
// change made while the game runs applies at the next start). 1 when a picked folder is in use.
extern "C" __declspec(dllexport) int __cdecl B200SaveFolder_Startup() {
    wchar_t choice[MAX_PATH], root[MAX_PATH], shortName[MAX_PATH], stem[MAX_PATH];
    char ansi[MAX_PATH];
    if (gSaveStarted)
        return gSaveRootA[0] != 0;
    gSaveStarted = 1;
    if (!BesideDll(VF_SAVE_CHOICE_FILE, choice) || !vf_save_choice_root(choice, root, MAX_PATH)
        || !vf_save_exe_stem(stem, MAX_PATH)) {
        Note(L"Save folder: Documents (the default)", 0);
        return 0;
    }
    if (!SaveFolderMake(root)) {
        Note(L"Save folder: Documents, because the folder picked in the patcher cannot be made now: ", root);
        return 0;
    }
    if (!SaveFolderAnsi(root, ansi, MAX_PATH)) {
        DWORD n = GetShortPathNameW(root, shortName, MAX_PATH);
        if (n == 0 || n >= MAX_PATH || !SaveFolderAnsi(shortName, ansi, MAX_PATH)) {
            Note(L"Save folder: Documents, because the game cannot be given this folder's name: ", root);
            return 0;
        }
    }
    // the game appends "\LDW\<name>\<file>" in a MAX_PATH buffer: room for its longest file name
    if (strlen(ansi) + 5 + wcslen(stem) + 1 + 40 >= MAX_PATH) {
        Note(L"Save folder: Documents, because this folder's path is too long for the game: ", root);
        return 0;
    }
    void **slot = SaveFolderImport(GetModuleHandleW(0), "SHELL32.dll", "SHGetSpecialFolderPathA");
    DWORD old;
    if (!slot || !VirtualProtect(slot, sizeof *slot, PAGE_READWRITE, &old)) {
        Note(L"Save folder: Documents, because the game's own Documents lookup was not found: ", root);
        return 0;
    }
    gSaveShGetOriginal = (ShGetFolderPathAFn)*slot;
    wcscpy_s(gSaveRootW, MAX_PATH, root);
    strcpy_s(gSaveRootA, MAX_PATH, ansi);
    *slot = (void *)&SaveFolderShGet;
    VirtualProtect(slot, sizeof *slot, old, &old);
    Note(L"Save folder (picked in the patcher): ", root);
    return 1;
}

// The folder that holds this copy's LDW folder when a picked one is in use (its full name), for every companion
// (runtime/native/common/save_folder.h vf_save_root_w). 0: the game uses the stock Documents.
extern "C" __declspec(dllexport) int __cdecl B200SaveFolder_SaveRoot(wchar_t *out, int cap) {
    if (!gSaveRootA[0] || !out || cap <= 0 || (int)wcslen(gSaveRootW) >= cap)
        return 0;
    wcscpy_s(out, cap, gSaveRootW);
    return (int)wcslen(out);
}

#ifndef B200SAVEFOLDER_TEST
BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        this_module = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
#endif
