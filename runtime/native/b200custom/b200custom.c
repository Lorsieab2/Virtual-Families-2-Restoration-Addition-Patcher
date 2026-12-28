/* vf2custom_b200.dll -- Custom Stuff: Your Own Names. The player's own first names join the game's list wherever the
   game names someone from it, and vf2lastnames_b200.dll (Last Names) adds the player's last names to its own.
   The rule, the lists and the hook are runtime/native/shared/custom_names.h's. vf2outfits_b200.dll starts it
   (StartFixCompanion); the patcher ships it only while its setting and Fix Vanilla Game Bugs are on. With empty lists
   nothing of the game is changed.

   The B200 executable is relocated and each matrix variant links to different addresses, so this DLL holds no game
   address: the whole naming routine (CVillagerBio::SetRandomName) is found once in the live image by its own bytes,
   with the operands that move left open (`??` below). Not found exactly once: nothing is done. */
#include "../shared/custom_names.h"

static HINSTANCE self_module;
static volatile int b200_custom_status;     /* 0 not started, 1 no lists, 2 another executable, 3 installed */

/* `??` is an operand that moves. */
static const char routine_head[] =
    "55 8B EC 53 56 8B 75 08 57 68 9D 00 00 00 8B F9 E8 ?? ?? ?? ?? 40 83 C4 04 89 47 08";
static const char routine_tail[] =
    "33 C9 33 F6 33 D2 39 4F 08 7E 1C 80 3C 19 2C 8D 41 01 89 45 08 8D 46 01 0F 45 C6 8B F0 8B 45 08 8B C8 3B 77 08 "
    "7C E4 8D 04 19 8A 08 80 F9 2C 74 17 0F 1F 84 00 00 00 00 00 88 4C 17 10 8D 40 01 8A 08 42 80 F9 2C 75 F1 "
    "C6 44 3A 10 00 5F 5E 5B 5D C2 04 00";
#define TAIL_EPILOGUE 77u                   /* 5F 5E 5B 5D C2 04 00, in routine_tail */
#define TAIL_LENGTH 84u
#define HEAD_TO_TAIL_MOST 0x120u

static int hex(char c) { return c <= '9' ? c - '0' : c - 'A' + 10; }

static int matches(const unsigned char *at, const char *pattern) {
    for (; *pattern; pattern += pattern[2] ? 3 : 2, ++at) {
        if (pattern[0] != '?' && *at != (unsigned char)(hex(pattern[0]) << 4 | hex(pattern[1]))) return 0;
    }
    return 1;
}

/* Where `pattern` (`length` bytes) is in [from, to), and how often (counted to 2). */
static const unsigned char *find(const unsigned char *from, const unsigned char *to, const char *pattern,
                                 unsigned int length, int *hits) {
    const unsigned char *first = NULL, *p;
    if ((unsigned int)(to - from) < length) return NULL;
    for (p = from; p <= to - length && *hits < 2; ++p) {
        if (matches(p, pattern)) {
            if (first == NULL) first = p;
            ++*hits;
        }
    }
    return first;
}

static int find_site(struct cn_site *site) {
    const unsigned char *base = (const unsigned char *)GetModuleHandleW(NULL), *head = NULL, *tail;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    const unsigned int head_length = (unsigned int)(sizeof routine_head / 3);
    static const unsigned char original[6] = { 0x33, 0xC9, 0x33, 0xF6, 0x33, 0xD2 };
    const unsigned char *end = NULL;
    int k, heads = 0, tails = 0;
    for (k = 0; k < nt->FileHeader.NumberOfSections; ++k) {
        const unsigned char *from = base + s[k].VirtualAddress, *found;
        int before = heads;
        if (!(s[k].Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
        found = find(from, from + s[k].Misc.VirtualSize, routine_head, head_length, &heads);
        if (heads > before) { head = found; end = from + s[k].Misc.VirtualSize; }
    }
    if (heads != 1 || head == NULL) return 0;
    if ((unsigned int)(end - head) > HEAD_TO_TAIL_MOST + TAIL_LENGTH) end = head + HEAD_TO_TAIL_MOST + TAIL_LENGTH;
    tail = find(head, end, routine_tail, TAIL_LENGTH, &tails);
    if (tails != 1) return 0;
    site->pool_push = (unsigned int)(ULONG_PTR)head + 9;
    site->copy = (unsigned int)(ULONG_PTR)tail;
    site->epilogue = site->copy + TAIL_EPILOGUE;
    memcpy(site->original, original, sizeof original);
    site->push_bio = 0x57;                  /* push edi */
    return 1;
}

static int unicode_text(void) {
    return GetModuleHandleW(L"vf2unicode_b200.dll") != NULL || GetModuleHandleW(L"vf2unicodefont_b200.dll") != NULL;
}

__declspec(dllexport) int __cdecl B200Custom_Status(void) { return b200_custom_status; }
__declspec(dllexport) int __cdecl CustomNames_LastCount(void) { return cn_count[CN_LAST]; }
__declspec(dllexport) const char *__cdecl CustomNames_LastName(int i) {
    return i >= 0 && i < cn_count[CN_LAST] ? cn_names[CN_LAST][i].text : NULL;
}

/* 1 when there is something to add and it was added. */
__declspec(dllexport) int __cdecl B200Custom_Startup(void) {
    struct cn_site site;
    wchar_t folder[MAX_PATH];
    if (b200_custom_status) return b200_custom_status == 3;
    b200_custom_status = 1;
    if (!cn_folder(self_module, folder)) return 0;
    cn_unicode = unicode_text;
    cn_read_lists(folder);
    if (cn_count[CN_MALE] + cn_count[CN_FEMALE] == 0) return cn_count[CN_LAST] != 0;
    b200_custom_status = 2;
    if (!find_site(&site) || !cn_install(&site)) return 0;
    b200_custom_status = 3;
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        self_module = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
