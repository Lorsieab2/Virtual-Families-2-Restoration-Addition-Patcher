// vf2fsmouse_b200.dll -- Fix Vanilla Game Bugs: in full screen, or in any game window bigger than the game's own
// 1024x768 picture, the mouse acts where the pointer is.
//
// A port of the Virtual Families 1 Fun Patcher's vf1fsmouse.dll (its #116), itself the Virtual Villagers Fun Patcher's
// "VVFP Fullscreen Mouse.dll" (v1.35.101): the same SDL2.dll checks, the same two import table entries, the same
// conversions. Only the way it proves the game's callers is Virtual Families 2's: the B200 executable is relocated
// and every matrix variant links its functions elsewhere, so the DLL holds no game address
// (runtime/b200_fsmouse_sites.py, b200fsmouse_sites.h).
//
// THE STOCK GAME. Virtual Families 2 draws a fixed 1024x768 picture and lets SDL 2.0.3 stretch it over the window
// (ldwGameWindowImpl's constructor: SDL_RenderSetLogicalSize), with black bars at the sides when the window is wider
// than 4:3: full screen ("full screen desktop", 0x1001; ldw.ini ships FullScreen=1), a maximized window, a window
// dragged bigger. SDL converts the coordinates in its mouse EVENTS to the game's own pixels (its renderer's event
// watch, SDL2.dll RVA 0xBBF0B: x = (x - viewport.x) / scale.x). But the game does not read the events' coordinates:
// on every mouse move, button press and release its event pump (ldwGameWindowImpl::CheckForEvents) asks
// SDL_GetMouseState, and SDL 2.0.3 answers that in WINDOW pixels, not converted. So whenever the window is bigger
// than the game's picture the game believes the mouse is further right and further down than it is: its pointer
// runs ahead of the hand and leaves the picture at the right and bottom edges, and clicks land on the wrong things.
// A window of exactly the game's size (scale 1, no bars) is the only case that works.
//
// WHAT THIS COMPANION DOES. It replaces two of the game's own imports from SDL2.dll (its import table entries; no
// byte of the game's code or of SDL2.dll is written):
//   SDL_GetMouseState      converts SDL's answer exactly as SDL converts its own events (the renderer's viewport and
//                          scale), then keeps it inside the game's picture (the bars count as its nearest edge, as
//                          the edge of the window always did); buttons unchanged;
//   SDL_WarpMouseInWindow  the reverse: the game moves the pointer in its own pixels (60 frames after it changes
//                          between full screen and a window, back to where it was; 10 frames after a resize, to the
//                          middle of the picture), so the pointer lands on the same spot of the picture.
// The renderer whose viewport and scale it reads is the game's own, found when the companion starts: ldwGame's
// constructor makes the one window and renderer (ldwGameWindow::Create -> ldwGameWindowImpl's constructor), before
// theGame::Init, where the executable's loader starts vf2outfits_b200.dll, which starts this DLL.
// While vf2sharp_b200.dll (Sharp Full Screen Picture) draws the picture itself, black bars or stretched, both
// conversions use the rectangle it says the picture fills (B200SharpPicture_Rect) instead of SDL's viewport.
//
// EVERY CALLER (b200_fsmouse_sites.py lists them): an import table entry serves every caller, and all ten callers
// of SDL_GetMouseState in the executable (the pump's three, GetCursorPos, Update's pointer picture, the four that
// keep the pointer for the warp, GetLeftButtonDown's buttons) want the game's own pixels; none converts the answer
// itself, and no companion DLL reads the mouse. The DLL installs only when the executable's calls of the two
// thunks are exactly those pinned calls: one more anywhere (a new caller in a later build) and it installs nothing,
// so nothing can be converted twice.
//
// ALL OR NONE. Installed only when SDL2.dll is loaded, reports version 2.0.3 and holds the stock bytes of the event
// watch's mouse-motion conversion (the viewport and scale it reads are the ones this companion reads); SDL has
// exactly one window, with a renderer; every pin is found once and the calls are the pinned calls; and both
// import table entries still hold SDL2.dll's own address. Otherwise nothing is changed. Started by
// vf2outfits_b200.dll (B200Outfits_Startup), on the game's own thread, only while Fix Vanilla Game Bugs is on (the
// executable's .vf2bugs byte loads that DLL). No file, no text, no save data, no debug output.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <math.h>

#include "b200fsmouse_sites.h"

typedef struct {
    unsigned char major, minor, patch;
} fm_sdl_version;
typedef void(__cdecl *fm_get_version_fn)(fm_sdl_version *);
typedef void *(__cdecl *fm_window_from_id_fn)(unsigned int);
typedef unsigned int(__cdecl *fm_mouse_state_fn)(int *, int *);
typedef void(__cdecl *fm_warp_fn)(void *, int, int);
typedef void *(__cdecl *fm_get_renderer_fn)(void *);
typedef void(__cdecl *fm_logical_size_fn)(void *, int *, int *);

// SDL_Renderer (2.0.3): logical_w, the viewport (x, y in window pixels) and the scale, as the event watch reads
// them (pinned by FM_WATCH below).
#define FM_LOGICAL_W 0xC4
#define FM_VIEWPORT_X 0xD4
#define FM_VIEWPORT_Y 0xD8
#define FM_SCALE_X 0x114
#define FM_SCALE_Y 0x118

// SDL_RendererEventWatch, case SDL_MOUSEMOTION (RVA 0xBBF0B): with a logical size, x -= viewport.x (+0xD4),
// y -= viewport.y (+0xD8), x /= scale.x (+0x114), y /= scale.y (+0x118), each truncated.
static const unsigned char FM_WATCH[] = {
    0x8B, 0x4D, 0x0C, 0x81, 0x39, 0x00, 0x04, 0x00, 0x00, 0x0F, 0x85, 0xA3, 0x01, 0x00, 0x00, 0x8B, 0x55, 0xFC,
    0x83, 0xBA, 0xC4, 0x00, 0x00, 0x00, 0x00, 0x0F, 0x84, 0x8E, 0x01, 0x00, 0x00, 0x8B, 0x45, 0x0C, 0x8B, 0x4D,
    0xFC, 0x8B, 0x50, 0x14, 0x2B, 0x91, 0xD4, 0x00, 0x00, 0x00, 0x8B, 0x45, 0x0C, 0x89, 0x50, 0x14, 0x8B, 0x4D,
    0x0C, 0x8B, 0x55, 0xFC, 0x8B, 0x41, 0x18, 0x2B, 0x82, 0xD8, 0x00, 0x00, 0x00, 0x8B, 0x4D, 0x0C, 0x89, 0x41,
    0x18, 0x8B, 0x55, 0x0C, 0xDB, 0x42, 0x14, 0x8B, 0x45, 0xFC, 0xD8, 0xB0, 0x14, 0x01, 0x00, 0x00,
};
#define FM_WATCH_RVA 0xBBF0Bu
#define FM_WATCH_Y_RVA 0xBBF6Eu   // fild [edx+0x18]; fdiv [eax+0x118]
static const unsigned char FM_WATCH_Y[] = {
    0x8B, 0x55, 0x0C, 0xDB, 0x42, 0x18, 0x8B, 0x45, 0xFC, 0xD8, 0xB0, 0x18, 0x01, 0x00, 0x00,
};

static fm_mouse_state_fn g_mouse_state;
static fm_warp_fn g_warp;
static fm_get_renderer_fn g_get_renderer;
static fm_logical_size_fn g_logical_size;
static void *volatile g_renderer;
static int g_installed;
#ifdef B200FSMOUSE_TEST
static HMODULE g_test_module;   // the harness's copy of the game, instead of this process's executable
#endif

// SDL2.dll when it is 2.0.3 with the stock event watch bytes, else NULL.
static HMODULE fm_sdl(void) {
    HMODULE sdl = GetModuleHandleA("SDL2.dll");
    if (sdl == NULL) return NULL;
    fm_get_version_fn get_version = (fm_get_version_fn)GetProcAddress(sdl, "SDL_GetVersion");
    if (get_version == NULL) return NULL;
    fm_sdl_version version;
    version.major = version.minor = version.patch = 0;
    get_version(&version);
    if (version.major != 2 || version.minor != 0 || version.patch != 3) return NULL;
    const unsigned char *base = (const unsigned char *)sdl;
    if (((const IMAGE_DOS_HEADER *)base)->e_magic != IMAGE_DOS_SIGNATURE) return NULL;
    const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE || FM_WATCH_RVA + sizeof FM_WATCH > nt->OptionalHeader.SizeOfImage ||
        FM_WATCH_Y_RVA + sizeof FM_WATCH_Y > nt->OptionalHeader.SizeOfImage) {
        return NULL;
    }
    for (unsigned i = 0; i < sizeof FM_WATCH; ++i)
        if (base[FM_WATCH_RVA + i] != FM_WATCH[i]) return NULL;
    for (unsigned i = 0; i < sizeof FM_WATCH_Y; ++i)
        if (base[FM_WATCH_Y_RVA + i] != FM_WATCH_Y[i]) return NULL;
    return sdl;
}

static const IMAGE_NT_HEADERS *fm_nt(HMODULE module) {
    const unsigned char *base = (const unsigned char *)module;
    if (((const IMAGE_DOS_HEADER *)base)->e_magic != IMAGE_DOS_SIGNATURE) return NULL;
    const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    return nt->Signature == IMAGE_NT_SIGNATURE ? nt : NULL;
}

// The import table entry for SDL2.dll's `name` in `module`, or NULL.
static void **fm_import(HMODULE module, const char *name) {
    const unsigned char *base = (const unsigned char *)module;
    const IMAGE_NT_HEADERS *nt = fm_nt(module);
    if (nt == NULL) return NULL;
    const IMAGE_DATA_DIRECTORY *dir = &nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (dir->VirtualAddress == 0) return NULL;
    for (const IMAGE_IMPORT_DESCRIPTOR *d = (const IMAGE_IMPORT_DESCRIPTOR *)(base + dir->VirtualAddress); d->Name != 0;
         ++d) {
        if (lstrcmpiA((const char *)(base + d->Name), "SDL2.dll") != 0 || d->OriginalFirstThunk == 0) continue;
        const IMAGE_THUNK_DATA *names = (const IMAGE_THUNK_DATA *)(base + d->OriginalFirstThunk);
        IMAGE_THUNK_DATA *slots = (IMAGE_THUNK_DATA *)(base + d->FirstThunk);
        for (; names->u1.AddressOfData != 0; ++names, ++slots) {
            if (IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal)) continue;
            if (lstrcmpA((const char *)((const IMAGE_IMPORT_BY_NAME *)(base + names->u1.AddressOfData))->Name, name) == 0)
                return (void **)&slots->u1.Function;
        }
    }
    return NULL;
}

// ---------------------------------------------------------------- proving every caller
struct fm_code {
    const unsigned char *start[16];
    unsigned size[16];
    unsigned count;
};

static bool fm_code_sections(HMODULE module, fm_code &code) {
    const IMAGE_NT_HEADERS *nt = fm_nt(module);
    if (nt == NULL) return false;
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    code.count = 0;
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        if (!(s[i].Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
        if (code.count == 16) return false;
        unsigned size = s[i].Misc.VirtualSize < s[i].SizeOfRawData ? s[i].Misc.VirtualSize : s[i].SizeOfRawData;
        code.start[code.count] = (const unsigned char *)module + s[i].VirtualAddress;
        code.size[code.count] = size;
        ++code.count;
    }
    return code.count > 0;
}

// The one relocated reference to `slot` in the whole image must be the 2nd byte of `jmp dword ptr [slot]`, and
// nothing may hold the address of that thunk. The thunk, or 0.
static unsigned fm_thunk(HMODULE module, unsigned slot) {
    const unsigned char *base = (const unsigned char *)module;
    const IMAGE_NT_HEADERS *nt = fm_nt(module);
    if (nt == NULL) return 0;
    const IMAGE_DATA_DIRECTORY *dir = &nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC];
    if (dir->VirtualAddress == 0 || dir->Size == 0) return 0;
    unsigned refs = 0, at = 0;
    for (int pass = 0; pass < 2; ++pass) {
        unsigned thunk = at - 2;
        const unsigned char *p = base + dir->VirtualAddress, *end = p + dir->Size;
        while (p + sizeof(IMAGE_BASE_RELOCATION) <= end) {
            const IMAGE_BASE_RELOCATION *block = (const IMAGE_BASE_RELOCATION *)p;
            if (block->SizeOfBlock < sizeof(IMAGE_BASE_RELOCATION) || p + block->SizeOfBlock > end) return 0;
            const WORD *e = (const WORD *)(block + 1);
            unsigned n = (block->SizeOfBlock - sizeof(IMAGE_BASE_RELOCATION)) / 2;
            for (unsigned i = 0; i < n; ++i) {
                if ((e[i] >> 12) != IMAGE_REL_BASED_HIGHLOW) continue;
                unsigned rva = block->VirtualAddress + (e[i] & 0xFFF);
                if (rva + 4 > nt->OptionalHeader.SizeOfImage) return 0;
                unsigned value = *(const unsigned *)(base + rva);
                if (pass == 0 && value == slot) {
                    ++refs;
                    at = (unsigned)(UINT_PTR)(base + rva);
                }
                if (pass == 1 && value == thunk) return 0;   // a pointer to the thunk: a caller we cannot see
            }
            p += block->SizeOfBlock;
        }
        if (pass == 0) {
            if (refs != 1) return 0;
            const unsigned char *t = (const unsigned char *)(UINT_PTR)(at - 2);
            if (t[0] != 0xFF || t[1] != 0x25) return 0;
        }
    }
    return at - 2;
}

static bool fm_calls(const unsigned char *site, unsigned target) {
    return site[0] == 0xE8 && (unsigned)(UINT_PTR)site + 5 + *(const int *)(site + 1) == target;
}

// Every E8 / E9 rel32 in the code whose destination is `target`, at every byte offset: each must be one of
// `want` (wantCount of them), and every one of `want` must be there.
static bool fm_calls_are_exactly(const fm_code &code, unsigned target, const unsigned *want, unsigned wantCount) {
    unsigned found = 0;
    for (unsigned s = 0; s < code.count; ++s) {
        const unsigned char *b = code.start[s];
        for (unsigned i = 0; i + 5 <= code.size[s]; ++i) {
            if ((b[i] != 0xE8 && b[i] != 0xE9) || (unsigned)(UINT_PTR)(b + i) + 5 + *(const int *)(b + i + 1) != target)
                continue;
            unsigned at = (unsigned)(UINT_PTR)(b + i);
            bool known = false;
            for (unsigned k = 0; k < wantCount; ++k)
                if (want[k] == at) known = true;
            if (!known || b[i] != 0xE8) return false;
            ++found;
        }
    }
    return found == wantCount;
}

// The one place of the code where pin `p` matches (its mask) with its pinned calls calling the thunks, else NULL.
static const unsigned char *fm_find_pin(const fm_code &code, const FsmPin &p, unsigned mouseThunk, unsigned warpThunk) {
    const unsigned char *found = NULL;
    for (unsigned s = 0; s < code.count; ++s) {
        const unsigned char *b = code.start[s];
        for (unsigned i = 0; i + p.len <= code.size[s]; ++i) {
            if (b[i] != p.bytes[0]) continue;
            unsigned k = 1;
            while (k < p.len && (p.mask[k] || b[i + k] == p.bytes[k])) ++k;
            if (k != p.len) continue;
            bool calls = true;
            for (unsigned c = 0; c < p.mouseCount; ++c)
                if (!fm_calls(b + i + p.mouse[c], mouseThunk)) calls = false;
            for (unsigned c = 0; c < p.warpCount; ++c)
                if (!fm_calls(b + i + p.warp[c], warpThunk)) calls = false;
            if (!calls) continue;
            if (found != NULL) return NULL;   // twice: not the function we know
            found = b + i;
        }
    }
    return found;
}

// 1 when every call of the two thunks in `module` is a pinned call and every pin is there once.
static bool fm_every_caller_known(HMODULE module, void **stateSlot, void **warpSlot) {
    fm_code code;
    if (!fm_code_sections(module, code)) return false;
    unsigned mouseThunk = fm_thunk(module, (unsigned)(UINT_PTR)stateSlot);
    unsigned warpThunk = fm_thunk(module, (unsigned)(UINT_PTR)warpSlot);
    if (mouseThunk == 0 || warpThunk == 0) return false;
    unsigned mouse[FSM_MOUSE_STATE_CALLS], warp[FSM_WARP_CALLS], nm = 0, nw = 0;
    for (unsigned i = 0; i < FSM_PIN_COUNT; ++i) {
        const FsmPin &p = FSM_PINS[i];
        const unsigned char *at = fm_find_pin(code, p, mouseThunk, warpThunk);
        if (at == NULL) return false;
        for (unsigned c = 0; c < p.mouseCount; ++c) {
            if (nm == FSM_MOUSE_STATE_CALLS) return false;
            mouse[nm++] = (unsigned)(UINT_PTR)(at + p.mouse[c]);
        }
        for (unsigned c = 0; c < p.warpCount; ++c) {
            if (nw == FSM_WARP_CALLS) return false;
            warp[nw++] = (unsigned)(UINT_PTR)(at + p.warp[c]);
        }
    }
    if (nm != FSM_MOUSE_STATE_CALLS || nw != FSM_WARP_CALLS) return false;
    return fm_calls_are_exactly(code, mouseThunk, mouse, nm) && fm_calls_are_exactly(code, warpThunk, warp, nw);
}

// ---------------------------------------------------------------- the conversions
static void fm_set(void **slot, void *value) {
    DWORD old;
    if (VirtualProtect(slot, sizeof *slot, PAGE_READWRITE, &old)) {
        *slot = value;
        VirtualProtect(slot, sizeof *slot, old, &old);
    }
}

typedef int(__cdecl *fm_picture_fn)(int *, int *, int *, int *);

// While vf2sharp_b200.dll (Sharp Full Screen Picture, the AI 4K Filter) draws the game's picture itself, the picture's
// place in the window is its own (black bars or stretched), not SDL's viewport: it says where (x, y, w, h in window
// pixels). As the Virtual Villagers Fun Patcher's "VVFP Fullscreen Mouse.dll" asks "VVFP Sharp Picture.dll".
// While vf2hdart_b200.dll (HD Upscaled Art) shows the 4x picture, it is asked first (B200HdArt_Rect: the rectangle
// it shows the picture in).
static int fm_picture(int *x, int *y, int *w, int *h) {
    static fm_picture_fn picture, hd;
    static bool hd_tried;
    if (!hd_tried) {
        HMODULE art = GetModuleHandleA("vf2hdart_b200.dll");   // only if it is already loaded
        if (art != NULL) hd = (fm_picture_fn)GetProcAddress(art, "B200HdArt_Rect");
        hd_tried = art != NULL;
    }
    if (hd != NULL && hd(x, y, w, h) && *w > 0 && *h > 0) return 1;
    if (picture == NULL) {
        HMODULE sharp = GetModuleHandleA("vf2sharp_b200.dll");   // only if it is already loaded
        if (sharp == NULL) return 0;
        picture = (fm_picture_fn)GetProcAddress(sharp, "B200SharpPicture_Rect");
        if (picture == NULL) return 0;
    }
    return picture(x, y, w, h) && *w > 0 && *h > 0;
}

// The window pixels SDL keeps -> the game's own pixels, exactly as SDL's event watch converts its events; inside
// the game's picture. Without a logical size (never, in this game) nothing changes. While the sharp picture is drawn,
// its own rectangle instead of SDL's viewport.
static void fm_to_game(int *x, int *y) {
    const unsigned char *r = (const unsigned char *)g_renderer;
    if (r == NULL || *(const int *)(r + FM_LOGICAL_W) == 0) return;
    int px, py, pw, ph;
    if (fm_picture(&px, &py, &pw, &ph)) {
        int w = 0, h = 0;
        g_logical_size(g_renderer, &w, &h);
        if (x != NULL) {
            int v = (int)floor((double)(*x - px) * (double)w / (double)pw);
            *x = v < 0 ? 0 : (v >= w ? w - 1 : v);
        }
        if (y != NULL) {
            int v = (int)floor((double)(*y - py) * (double)h / (double)ph);
            *y = v < 0 ? 0 : (v >= h ? h - 1 : v);
        }
        return;
    }
    float sx = *(const float *)(r + FM_SCALE_X);
    float sy = *(const float *)(r + FM_SCALE_Y);
    if (!(sx > 0.0f) || !(sy > 0.0f)) return;
    int w = 0, h = 0;
    g_logical_size(g_renderer, &w, &h);
    if (x != NULL) {
        int v = (int)((double)(*x - *(const int *)(r + FM_VIEWPORT_X)) / (double)sx);
        *x = v < 0 ? 0 : (v >= w ? w - 1 : v);
    }
    if (y != NULL) {
        int v = (int)((double)(*y - *(const int *)(r + FM_VIEWPORT_Y)) / (double)sy);
        *y = v < 0 ? 0 : (v >= h ? h - 1 : v);
    }
}

// The game's own pixels -> window pixels: the middle of that game pixel on the screen.
static void fm_to_window(void *renderer, int *x, int *y) {
    const unsigned char *r = (const unsigned char *)renderer;
    if (r == NULL || *(const int *)(r + FM_LOGICAL_W) == 0) return;
    int px, py, pw, ph;
    if (fm_picture(&px, &py, &pw, &ph)) {
        int w = 0, h = 0;
        g_logical_size(renderer, &w, &h);
        if (w <= 0 || h <= 0) return;
        double ax = (double)pw / w, ay = (double)ph / h;
        *x = px + (int)ceil((double)*x * ax + (ax > 1.0 ? (ax - 1.0) * 0.5 : 0.0));
        *y = py + (int)ceil((double)*y * ay + (ay > 1.0 ? (ay - 1.0) * 0.5 : 0.0));
        return;
    }
    float sx = *(const float *)(r + FM_SCALE_X);
    float sy = *(const float *)(r + FM_SCALE_Y);
    if (!(sx > 0.0f) || !(sy > 0.0f)) return;
    // The window pixels of game pixel x are those from x * scale (inclusive) to (x + 1) * scale: the whole one
    // nearest their middle (the scale is at least 1 -- the window is never smaller than the game's picture).
    *x = *(const int *)(r + FM_VIEWPORT_X) + (int)ceil((double)*x * sx + ((double)sx - 1.0) * 0.5);
    *y = *(const int *)(r + FM_VIEWPORT_Y) + (int)ceil((double)*y * sy + ((double)sy - 1.0) * 0.5);
}

// The game's renderer: the one SDL window's (ids are given from 1 up; a few are looked at, and exactly one window
// with a renderer must be there), else NULL.
static void *fm_game_renderer(HMODULE sdl) {
    fm_window_from_id_fn from_id = (fm_window_from_id_fn)GetProcAddress(sdl, "SDL_GetWindowFromID");
    if (from_id == NULL || g_get_renderer == NULL) return NULL;
    void *found = NULL;
    int windows = 0;
    for (unsigned id = 1; id <= 64; ++id) {
        void *window = from_id(id);
        if (window != NULL) {
            ++windows;
            found = g_get_renderer(window);
        }
    }
    return windows == 1 ? found : NULL;
}

static unsigned int __cdecl fm_mouse_state(int *x, int *y) {
    unsigned int buttons = g_mouse_state(x, y);
    __try {
        fm_to_game(x, y);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
    return buttons;
}

static void __cdecl fm_warp(void *window, int x, int y) {
    __try {
        void *renderer = g_get_renderer(window);
        fm_to_window(renderer != NULL ? renderer : g_renderer, &x, &y);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
    g_warp(window, x, y);
}

// 1 when the hooks are installed (for the tests), else 0.
extern "C" __declspec(dllexport) int __cdecl B200FullscreenMouse_Installed(void) {
    return g_installed;
}

#ifdef B200FSMOUSE_TEST
// The harness runs a copy of the game's own code mapped into its process: look at that copy instead.
extern "C" __declspec(dllexport) void __cdecl B200FullscreenMouse_TestUseModule(HMODULE module) {
    g_test_module = module;
}

// The two conversions, for the harness: 1 = window -> game, 0 = game -> window.
extern "C" __declspec(dllexport) void __cdecl B200FullscreenMouse_TestConvert(int to_game, int *x, int *y) {
    if (to_game) fm_to_game(x, y);
    else fm_to_window(g_renderer, x, y);
}

// The proof alone (no install): 1 when every caller is known in `module`.
extern "C" __declspec(dllexport) int __cdecl B200FullscreenMouse_TestEveryCallerKnown(HMODULE module) {
    void **s = fm_import(module, "SDL_GetMouseState"), **w = fm_import(module, "SDL_WarpMouseInWindow");
    return s != NULL && w != NULL && fm_every_caller_known(module, s, w) ? 1 : 0;
}
#endif

// Called once by vf2outfits_b200.dll, before the game loop starts, on the game's own thread. 1 when installed;
// 0 (the stock game) otherwise.
extern "C" __declspec(dllexport) int __cdecl B200FullscreenMouse_Startup(void) {
    if (g_installed) return 1;
    HMODULE sdl = fm_sdl();
    if (sdl == NULL) return 0;
    HMODULE module = GetModuleHandleW(NULL);
#ifdef B200FSMOUSE_TEST
    if (g_test_module != NULL) module = g_test_module;
#endif
    g_get_renderer = (fm_get_renderer_fn)GetProcAddress(sdl, "SDL_GetRenderer");
    g_logical_size = (fm_logical_size_fn)GetProcAddress(sdl, "SDL_RenderGetLogicalSize");
    void **state_slot = fm_import(module, "SDL_GetMouseState");
    void **warp_slot = fm_import(module, "SDL_WarpMouseInWindow");
    if (g_get_renderer == NULL || g_logical_size == NULL || state_slot == NULL || warp_slot == NULL) return 0;
    if (*state_slot != (void *)GetProcAddress(sdl, "SDL_GetMouseState") ||
        *warp_slot != (void *)GetProcAddress(sdl, "SDL_WarpMouseInWindow")) {
        return 0;   // not SDL2.dll's own any more: someone else's hook
    }
    bool known = false;
    __try {
        known = fm_every_caller_known(module, state_slot, warp_slot);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        known = false;
    }
    if (!known) return 0;   // another build of the game: a caller this DLL does not know
    g_renderer = fm_game_renderer(sdl);
    if (g_renderer == NULL) return 0;   // no window yet, or more than one: not the game as it starts
    g_mouse_state = (fm_mouse_state_fn)*state_slot;
    g_warp = (fm_warp_fn)*warp_slot;
    fm_set(state_slot, (void *)fm_mouse_state);
    fm_set(warp_slot, (void *)fm_warp);
    g_installed = 1;
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
