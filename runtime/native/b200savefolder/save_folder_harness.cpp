// save_folder_harness.cpp -- runs vf2savefolder_b200.dll's own source (b200savefolder.cpp, with the resolver header
// runtime/native/common/save_folder.h) in a small executable that imports SHGetSpecialFolderPathA from SHELL32 as
// the game does, so the hook is checked on a real import table. tests/test_vf2_save_folder.py builds it (32-bit MSVC,
// /W4 /WX), copies it into a temp folder and runs it there: every folder it reads or makes is under that folder, never
// the player's Documents (the default case only asks Windows where Documents is, as the game does).
//
//   save_folder_harness parse <folder>     the choice file reader's rules, on files written in <folder>
//   save_folder_harness stem               prints this executable's name cut at its first dot
//   save_folder_harness hook               with "Save Folder.txt" beside the executable: B200SaveFolder_Startup,
//                                          then what the executable's own SHGetSpecialFolderPathA answers
// Prints "PASS ..." / "FAIL ..." lines and "== <n> check(s), <k> failure(s) ==".
#define B200SAVEFOLDER_TEST
#define VF_SAVE_PROVIDER_DLL NULL      // this executable exports B200SaveFolder_SaveRoot itself
#include "b200savefolder.cpp"
#include <stdio.h>

static int checks, failures;

static void Check(bool ok, const char *what) {
    ++checks;
    if (!ok) ++failures;
    printf("%s %s\n", ok ? "PASS" : "FAIL", what);
}

static bool WriteRaw(const wchar_t *path, const char *bytes) {
    HANDLE h = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD written;
    BOOL ok = WriteFile(h, bytes, (DWORD)strlen(bytes), &written, NULL);
    CloseHandle(h);
    return ok != 0;
}

// The reader on `bytes`: 1 and the root, or 0.
static int Parse(const wchar_t *folder, const char *bytes, wchar_t *root) {
    wchar_t path[MAX_PATH];
    swprintf(path, MAX_PATH, L"%s\\Save Folder.txt", folder);
    if (!WriteRaw(path, bytes)) return -1;
    return vf_save_choice_root(path, root, MAX_PATH);
}

static void ParseCases(const wchar_t *folder) {
    wchar_t root[MAX_PATH], tiny[3];
    Check(Parse(folder, "; comment\r\nversion=1\r\nfolder=D:\\My Saves\\LDW\\Virtual Families 2 - Modded B212\r\n",
                root) == 1 && wcscmp(root, L"D:\\My Saves") == 0, "a picked folder: its root");
    Check(Parse(folder, "\xEF\xBB\xBFversion=1\nfolder=D:\\Saves\\LDW\\Game\n", root) == 1
          && wcscmp(root, L"D:\\Saves") == 0, "a byte-order mark and LF lines");
    Check(Parse(folder, "  VERSION = 1 \r\n FOLDER = E:\\A\\ldw\\G \r\n", root) == 1 && wcscmp(root, L"E:\\A") == 0,
          "keys in any case, spaces around them");
    Check(Parse(folder, "version=1\r\nfolder=D:\\LDW\\Game\r\n", root) == 1 && wcscmp(root, L"D:\\") == 0,
          "the top of a drive: D:\\");
    Check(Parse(folder, "version=1\r\nfolder=\\\\server\\share\\Saves\\LDW\\Game\r\n", root) == 1
          && wcscmp(root, L"\\\\server\\share\\Saves") == 0, "a network folder");
    Check(Parse(folder, "version=1\r\nfolder=D:\\My Saves\\LDW\\Game\\\\\r\n", root) == 1
          && wcscmp(root, L"D:\\My Saves") == 0, "trailing slashes");
    Check(Parse(folder, "version=1\r\nfolder=C:\\\xE5\xAD\x98\xE6\xA1\xA3\\LDW\\Game\r\n", root) == 1
          && wcscmp(root, L"C:\\\x5B58\x6863") == 0, "a UTF-8 name");
    Check(Parse(folder, "version=1\r\nfolder=\r\n", root) == 0 && root[0] == 0, "folder= empty: the default");
    Check(Parse(folder, "; nothing\r\n", root) == 0, "no keys: the default");
    Check(Parse(folder, "", root) == 0, "an empty file: the default");
    Check(Parse(folder, "version=2\r\nfolder=D:\\My Saves\\LDW\\Game\r\n", root) == 0, "another version: the default");
    Check(Parse(folder, "folder=D:\\My Saves\\LDW\\Game\r\n", root) == 0, "no version: the default");
    Check(Parse(folder, "version=1\r\nfolder=My Saves\\LDW\\Game\r\n", root) == 0, "a relative folder: the default");
    Check(Parse(folder, "version=1\r\nfolder=D:\\My Saves\\Game\r\n", root) == 0, "not <root>\\LDW\\<name>: the default");
    Check(Parse(folder, "version=1\r\nfolder=D:\\My Saves\\LDWX\\Game\r\n", root) == 0, "LDWX is not LDW");
    Check(Parse(folder, "version=1\r\nfolder=D:\\My Saves\\LDW\r\n", root) == 0, "LDW without a name: the default");
    Check(Parse(folder, "version=1\r\nfolder=D:\\\xFF\xFE\\LDW\\Game\r\n", root) == 0, "not UTF-8: the default");
    Check(Parse(folder, "version=1\r\nfolder=D:\\My Saves\\LDW\\Game\r\nfolder=\r\n", root) == 0,
          "the last folder= wins");
    wchar_t missing[MAX_PATH];
    swprintf(missing, MAX_PATH, L"%s\\no such file.txt", folder);
    Check(vf_save_choice_root(missing, root, MAX_PATH) == 0, "no file: the default");
    wchar_t path[MAX_PATH];
    swprintf(path, MAX_PATH, L"%s\\Save Folder.txt", folder);
    WriteRaw(path, "version=1\r\nfolder=D:\\LDW\\Game\r\n");
    Check(vf_save_choice_root(path, tiny, 3) == 0, "a root that does not fit: the default, nothing written past it");
}

static void Hook() {
    char got[MAX_PATH], other[MAX_PATH];
    wchar_t wide[MAX_PATH], folder[MAX_PATH];
    int installed = B200SaveFolder_Startup();
    printf("STARTUP %d\n", installed);
    BOOL ok = SHGetSpecialFolderPathA(NULL, got, CSIDL_PERSONAL, FALSE);
    printf("PERSONAL %d %s\n", ok, got);
    ok = SHGetSpecialFolderPathA(NULL, other, CSIDL_APPDATA, FALSE);
    printf("APPDATA %d %s\n", ok, other);
    int n = B200SaveFolder_SaveRoot(wide, MAX_PATH);
    char utf8[MAX_PATH * 3];
    WideCharToMultiByte(CP_UTF8, 0, n > 0 ? wide : L"", -1, utf8, (int)sizeof utf8, 0, 0);
    printf("SAVEROOT %d %s\n", n, utf8);
    if (vf_save_folder_w(folder, MAX_PATH, 0)) {
        WideCharToMultiByte(CP_UTF8, 0, folder, -1, utf8, (int)sizeof utf8, 0, 0);
        printf("SAVEFOLDER %s\n", utf8);
    }
    Check(B200SaveFolder_Startup() == installed, "a second start changes nothing");
    if (installed) {
        // the folder taken away while the game runs: made again at the next question
        RemoveDirectoryW(gSaveRootW);
        SHGetSpecialFolderPathA(NULL, got, CSIDL_PERSONAL, FALSE);
        Check(GetFileAttributesW(gSaveRootW) != INVALID_FILE_ATTRIBUTES, "a missing folder is made again");
    }
}

int wmain(int argc, wchar_t **argv) {
    if (argc >= 3 && wcscmp(argv[1], L"parse") == 0) {
        ParseCases(argv[2]);
    } else if (argc >= 2 && wcscmp(argv[1], L"stem") == 0) {
        wchar_t stem[MAX_PATH];
        char utf8[MAX_PATH * 3];
        Check(vf_save_exe_stem(stem, MAX_PATH) != 0, "the executable's name");
        WideCharToMultiByte(CP_UTF8, 0, stem, -1, utf8, (int)sizeof utf8, 0, 0);
        printf("STEM %s\n", utf8);
    } else if (argc >= 2 && wcscmp(argv[1], L"hook") == 0) {
        Hook();
    } else {
        printf("usage: save_folder_harness parse <folder> | stem | hook\n");
        return 2;
    }
    printf("== %d check(s), %d failure(s) ==\n", checks, failures);
    return failures ? 1 : 0;
}
