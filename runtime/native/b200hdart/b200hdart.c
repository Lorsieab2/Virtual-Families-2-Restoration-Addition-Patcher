/* vf2hdart_b200.dll -- "HD Upscaled Art": Virtual Families 2 drawn with its pictures made 4x bigger by waifu2x, into
   a 4096x3072 picture shown fitted to the window (the picture kit 8.0-pre, native/common/upscaled_art.h and .hlsl:
   the Fish and Plant Tycoon Fix Patcher's, byte for byte; the owner, 2026-12-10, LDW Ultimate HD Remaster).

   THE GAME.  Virtual Families 2 (SDL 2.0.3) draws a fixed 1024x768 picture, ldwGameWindowImpl + 30h (an SDL
   surface), and hands it to SDL once a frame (SDL_UpdateTexture, RenderClear, RenderCopy, RenderPresent).  Pictures
   reach that screen through three paths, all hooked here (runtime/b200_hdart_sites.py; the pins are proved by
   runtime/tools/gen_b200_hdart_sites.py in the cores and every matrix executable):
     * SDL_UpperBlit (its import slot): every picture drawn at 100% (grids, the cursor, letters, and the blitter's
       own fast path).  Mirrored only when the screen is the destination (the snapshots copy FROM the screen).
     * ldwGameWindowImpl::BlitRectWithAlpha (entry): every scaled or faded draw.  With Skin Tones on, its entry is
       Skin Tones' jump: this DLL then goes BETWEEN Skin Tones and the game (vf2skin_b200.dll's B200Skin_ChainBlit),
       so it sees the arguments after Skin Tones swapped a toned row in.  A toned row is a surface the game never
       loaded by name: it has no art, so its blocks are made from the screen (the AI 4K look), never in the wrong
       colors.  The kit's skin path (ua_toned, still to come) is where toned people will get art.
     * ldwGameWindowImpl::FillRect (entry): the fills, the daytime haze and the night's blue included; the same
       fill is drawn into the 4x picture (ua_filled), so art under a tint stays upscaled.
   And the picture's name and its colored copies:
     * ldwImageImpl::ldwImageImpl(const char *) (entry): every picture loaded from a file (ua_loaded): its art is
       "Upscaled Art\<name>.png" beside this DLL.
     * ldwFontImpl::GetImage(ldwColor) (entry, written at the first frame: Unicode Text, which the executable's
       loader starts after this DLL, pins GetImage whole): a font's sheet in a color (ua_recolored).
     * SDL_FreeSurface (its import slot): a freed surface is forgotten (its pointer may come back for another
       picture).
   Anything else (pixel writes, lines, the snapshots) is caught by the kit's check of the screen.

   THE FRAME.  vf2sharp_b200.dll (Sharp Full Screen Picture, the AI 4K Filter) owns the frame: it has put its
   wrappers in the four frame import slots.  This DLL goes in front of two of them: SDL_UpdateTexture (the frame's
   pixels are the screen's: nothing to copy, and SDL's own texture upload is skipped while the 4x picture is shown)
   and SDL_RenderPresent (ua_show, at the very rectangle Sharp reports, B200SharpPicture_Rect: black bars or stretch,
   so the mouse and a click on a bar act exactly as with the filter).  On any failure of our device the kit stops
   for the session (ua_fail) and Sharp's AI 4K Filter draws from the next frame on.

   STARTED by vf2outfits_b200.dll right after vf2sharp_b200.dll (theGame::Init, the game's own thread) while this
   file is beside it (the patcher ships it with Sharp Full Screen Picture).  It installs only when "Sharp Picture.ini" beside it says Style=upscaled-art, the "Upscaled Art" folder is there, SDL is 2.0.3,
   Sharp is installed, every pin is found exactly once and every hooked entry holds its proved bytes: all or nothing.
   Game files and saves are untouched; the kit keeps its art cache in %LOCALAPPDATA%\picture_kit.  No text, no debug
   output. */
#pragma warning(disable : 4505)   /* the kit's functions this game does not call */
#pragma warning(disable : 4996)

#define UA_SDL2 1
#include "upscaled_art.h"
#include "b200hdart_sites.h"

typedef void(__cdecl *hd_get_version_fn)(unsigned char *);
typedef int(__cdecl *hd_blit_fn)(void *, const int *, void *, int *);
typedef void(__cdecl *hd_free_fn)(void *);
typedef int(__cdecl *hd_update_fn)(void *, const void *, const void *, int);
typedef void(__cdecl *hd_present_fn)(void *);
typedef int(__cdecl *hd_rect_fn)(int *, int *, int *, int *);
typedef void *(__cdecl *hd_window_from_id_fn)(unsigned int);
typedef int(__cdecl *hd_wm_info_fn)(void *, void *);
typedef void *(__cdecl *hd_chain_fn)(void *);
typedef void(__fastcall *hd_ex_fn)(void *, void *, void *, int, int, int, int, int, int, float, float, int);
typedef void(__fastcall *hd_fill_fn)(void *, void *, const int *, float, float, float, float);
typedef void *(__fastcall *hd_loader_fn)(void *, void *, const char *);
typedef void *(__fastcall *hd_image_fn)(void *, void *, unsigned int);

/* What the DLL did (read by the tests and the speed proof; never written to a file). */
typedef struct {
    unsigned magic, version;
    unsigned installed;   /* every hook is in */
    unsigned chained;     /* 1: the blitter through Skin Tones (B200Skin_ChainBlit); 2: its own entry hook; 0 none */
    unsigned text;        /* the font's colored copies are followed (GetImage hooked at the first frame) */
    unsigned loaded;      /* pictures named by the loader */
    unsigned recolored;   /* colored copies noted */
    unsigned drawn;       /* scaled or faded draws noted */
    unsigned blits;       /* plain blits onto the screen noted */
    unsigned fills;       /* fills noted */
    unsigned frames;      /* frames shown from the 4x picture */
    unsigned failed;      /* 1: the kit stopped for the session (the AI 4K Filter draws) */
} HdStatus;
__declspec(dllexport) volatile HdStatus B200HdArt_Status = {HDA_STATUS_MAGIC, 1u, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};

static HMODULE g_self;
static unsigned g_sites[HDA_SITE_COUNT];
static unsigned char *g_tramp;            /* trampolines (this DLL's memory) */
static void **g_blit_slot, **g_free_slot, **g_update_slot, **g_present_slot;
static hd_blit_fn g_blit_next;
static hd_free_fn g_free_next;
static hd_update_fn g_update_next;
static hd_present_fn g_present_next;
static hd_ex_fn g_ex_next;
static hd_fill_fn g_fill_next;
static hd_loader_fn g_loader_next;
static hd_image_fn g_image_next;
static hd_rect_fn g_sharp_rect;
static void *g_screen;                    /* the game's screen surface (ldwGameWindowImpl + 30h) */
static HWND g_hwnd;
static int g_installed, g_text_tried, g_showing;

/* ---- the screen ------------------------------------------------------------------------------------------------- */

/* The game's screen, as the hooks see it: 1024x768, 32 bits, its pixels for the kit. */
static int hd_screen(void *screen) {
    if (screen == NULL || UA_SURF_W(screen) != HDA_SCREEN_W || UA_SURF_H(screen) != HDA_SCREEN_H ||
        UA_FORMAT(screen) == NULL || UA_BPP(UA_FORMAT(screen)) != 32 || UA_PIXELS(screen) == NULL) {
        return 0;
    }
    g_screen = screen;
    ua_screen = (const unsigned char *)UA_PIXELS(screen);
    ua_screen_pitch = UA_PITCH(screen);
    return 1;
}

static int hd_window_screen(void *window) {
    return window != NULL && hd_screen(*(void **)((char *)window + HDA_SCREEN_FIELD));
}

/* The screen is learnt from the first draw (the frame needs it before anything is mirrored). */
static void hd_learn_screen(void *window) {
    if (g_screen == NULL && !ua_failed) {
        __try {
            hd_window_screen(window);
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
    }
}

/* ---- the draws -------------------------------------------------------------------------------------------------- */

/* ldwGameWindowImpl::BlitRectWithAlpha (thiscall, ret 28h), entered from the game (or from Skin Tones' hook, with the
   game's own frame): the scaled or faded draws are noted; a plain one is its own SDL_UpperBlit, noted there. */
static void __fastcall hd_blit_ex(void *self, void *edx, void *src, int x, int y, int left, int top, int right,
                                  int bottom, float alpha, float scale, int centred) {
    int mirror = 0, sw = right - left, sh = bottom - top, dx = x, dy = y, dw = 0, dh = 0;
    hd_learn_screen(self);
    if (ua_live && !ua_failed && src != NULL && alpha > 0.0f && scale > 0.0f && sw > 0 && sh > 0 &&
        !(alpha == 1.0f && scale == 1.0f)) {
        __try {
            dw = (int)((float)sw * scale);   /* as the game: truncated, centred by C division */
            dh = (int)((float)sh * scale);
            if (dw > 0 && dh > 0 && hd_window_screen(self)) {
                if (centred & 0xFF) {
                    dx -= (dw - sw) / 2;
                    dy -= (dh - sh) / 2;
                }
                ua_sync(dx - 1, dy - 1, dw + 2, dh + 2);
                mirror = 1;
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            mirror = 0;
        }
    }
    g_ex_next(self, edx, src, x, y, left, top, right, bottom, alpha, scale, centred);
    if (mirror && ua_fn.lock(src) == 0) {
        __try {
            ua_drew(src, left, top, sw, sh, dx, dy, dw, dh, alpha, 0xFFFFFFu, UA_DREW_BLEND, scale != 1.0f);
            ++B200HdArt_Status.drawn;
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            ua_fail();
        }
        ua_fn.unlock(src);
    }
}

/* SDL_UpperBlit (its import slot): a picture drawn at 100% onto the screen. */
static int __cdecl hd_upper_blit(void *src, const int *sr, void *dst, int *dr) {
    int mirror = 0, c[6], result;
    if (ua_live && !ua_failed && src != NULL && dst != NULL && dst == g_screen && src != dst) {
        __try {
            if (hd_screen(dst)) {
                mirror = ua_clip_blit(src, sr, dst, dr != NULL ? dr[0] : 0, dr != NULL ? dr[1] : 0, c);
                if (mirror) ua_before(src, c);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            mirror = 0;
        }
    }
    result = g_blit_next(src, sr, dst, dr);
    if (mirror && result == 0 && ua_fn.lock(src) == 0) {
        __try {
            ua_after_blit(src, c);
            ++B200HdArt_Status.blits;
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            ua_fail();
        }
        ua_fn.unlock(src);
    }
    return result;
}

/* ldwGameWindowImpl::FillRect(rect, r, g, b, a) (thiscall, ret 14h): clipped to the window's clip rectangle; alpha 1
   is a plain fill of SDL_MapRGB(trunc(c * 255)), else the game's own blend at trunc(a * 255 + 0.5). */
static void __fastcall hd_fill(void *self, void *edx, const int *rect, float r, float g, float b, float a) {
    int mirror = 0, x0 = 0, y0 = 0, w = 0, h = 0, blend = a != 1.0f;
    hd_learn_screen(self);
    if (ua_live && !ua_failed && rect != NULL) {
        __try {
            const int *clip = (const int *)((const char *)self + HDA_CLIP_FIELD);
            if (rect[0] <= clip[2] && rect[2] >= clip[0] && rect[1] <= clip[3] && rect[3] >= clip[1] &&
                hd_window_screen(self)) {
                x0 = rect[0] > clip[0] ? rect[0] : clip[0];
                y0 = rect[1] > clip[1] ? rect[1] : clip[1];
                w = (rect[2] < clip[2] ? rect[2] : clip[2]) - x0;
                h = (rect[3] < clip[3] ? rect[3] : clip[3]) - y0;
                mirror = w > 0 && h > 0 && a >= 0.0f;
                if (mirror && blend) ua_sync(x0, y0, w, h);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            mirror = 0;
        }
    }
    g_fill_next(self, edx, rect, r, g, b, a);
    if (mirror) {
        __try {
            unsigned int alpha = blend ? (unsigned int)(int)(a * 255.0f + 0.5f) : 255u;
            unsigned int argb = (alpha > 255u ? 255u : alpha) << 24 | ((unsigned int)(int)(r * 255.0f) & 0xFFu) << 16 |
                                ((unsigned int)(int)(g * 255.0f) & 0xFFu) << 8 | ((unsigned int)(int)(b * 255.0f) & 0xFFu);
            ua_filled(x0, y0, w, h, argb, blend);
            ++B200HdArt_Status.fills;
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            ua_fail();
        }
    }
}

/* ldwImageImpl::ldwImageImpl(const char *name) (thiscall, ret 4): this+0 is the picture's SDL surface. */
static void *__fastcall hd_loader(void *self, void *edx, const char *name) {
    void *result = g_loader_next(self, edx, name);
    __try {
        if (self != NULL && *(void **)self != NULL && name != NULL) {
            ua_loaded(*(void **)self, name);
            ++B200HdArt_Status.loaded;
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
    return result;
}

/* ldwFontImpl::GetImage(ldwColor 0xAABBGGRR) (thiscall, ret 4): the white sheet ANDed with the color, a copy kept per
   color (white is the sheet itself). */
static void *__fastcall hd_get_image(void *font, void *edx, unsigned int color) {
    void *made = g_image_next(font, edx, color);
    __try {
        void *image = font != NULL ? *(void **)((char *)font + HDA_FONT_IMAGE_FIELD) : NULL;
        void *sheet = image != NULL ? *(void **)image : NULL;
        if (made != NULL && sheet != NULL && made != sheet) {
            ua_recolored(made, sheet, ((color & 0xFFu) << 16) | (color & 0xFF00u) | ((color >> 16) & 0xFFu));
            ++B200HdArt_Status.recolored;
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
    return made;
}

static void __cdecl hd_free(void *surface) {
    if (surface != NULL) {
        __try {
            ua_forget(surface);
            if (surface == g_screen) g_screen = NULL;
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
    }
    g_free_next(surface);
}

/* ---- writing the hooks ------------------------------------------------------------------------------------------ */

static void hd_set_slot(void **slot, void *value) {
    DWORD old;
    if (VirtualProtect(slot, sizeof *slot, PAGE_READWRITE, &old)) {
        *slot = value;
        VirtualProtect(slot, sizeof *slot, old, &old);
    }
}

/* A jump at `entry` to `handler` (5 bytes). */
static int hd_jump(unsigned entry, const void *handler) {
    DWORD old;
    unsigned char *p = (unsigned char *)(UINT_PTR)entry;
    if (!VirtualProtect(p, 5, PAGE_EXECUTE_READWRITE, &old)) return 0;
    p[0] = 0xE9;
    *(int *)(p + 1) = (int)((unsigned)(UINT_PTR)handler - (entry + 5));
    VirtualProtect(p, 5, old, &old);
    FlushInstructionCache(GetCurrentProcess(), p, 5);
    return 1;
}

/* The hook's stolen bytes (exactly the proved ones) and a jump back, in this DLL's trampolines; its address. */
static void *hd_trampoline(int hook) {
    const HdaHook *k = &HDA_HOOKS[hook];
    unsigned entry = g_sites[k->site];
    unsigned char *t = g_tramp + 32 * hook;
    unsigned i;
    for (i = 0; i < k->steal; ++i) {
        if (((const unsigned char *)(UINT_PTR)entry)[i] != k->head[i]) return NULL;
    }
    memcpy(t, (const void *)(UINT_PTR)entry, k->steal);
    t[k->steal] = 0xE9;
    *(int *)(t + k->steal + 1) = (int)((entry + k->steal) - ((unsigned)(UINT_PTR)t + k->steal + 5));
    return t;
}

/* The executable's import slot for SDL2.dll's `name`, or NULL. */
static void **hd_import(HMODULE module, const char *name) {
    const unsigned char *base = (const unsigned char *)module;
    const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    const IMAGE_DATA_DIRECTORY *dir = &nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    const IMAGE_IMPORT_DESCRIPTOR *d;
    if (dir->VirtualAddress == 0) return NULL;
    for (d = (const IMAGE_IMPORT_DESCRIPTOR *)(base + dir->VirtualAddress); d->Name != 0; ++d) {
        const IMAGE_THUNK_DATA *names;
        IMAGE_THUNK_DATA *slots;
        if (lstrcmpiA((const char *)(base + d->Name), "SDL2.dll") != 0 || d->OriginalFirstThunk == 0) continue;
        names = (const IMAGE_THUNK_DATA *)(base + d->OriginalFirstThunk);
        slots = (IMAGE_THUNK_DATA *)(base + d->FirstThunk);
        for (; names->u1.AddressOfData != 0; ++names, ++slots) {
            if (!IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal) &&
                lstrcmpA((const char *)((const IMAGE_IMPORT_BY_NAME *)(base + names->u1.AddressOfData))->Name,
                         name) == 0) {
                return (void **)&slots->u1.Function;
            }
        }
    }
    return NULL;
}

static int hd_inside(HMODULE module, const void *p) {
    const BYTE *base = (const BYTE *)module;
    const IMAGE_NT_HEADERS32 *nt;
    if (base == NULL) return 0;
    nt = (const IMAGE_NT_HEADERS32 *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    return (const BYTE *)p >= base && (const BYTE *)p < base + nt->OptionalHeader.SizeOfImage;
}

/* Each pin found exactly once in the executable's code; every site derived, each derivation agreeing. */
static unsigned hd_scan(const unsigned char *base, unsigned size, const HdaPin *pin, unsigned *hits) {
    unsigned first = 0, key = 0, pos, i;
    while (key < pin->len && pin->mask[key]) ++key;
    if (key == pin->len || size < pin->len) return 0;
    for (pos = 0; pos + pin->len <= size; ++pos) {
        if (base[pos + key] != pin->bytes[key]) continue;
        for (i = 0; i < pin->len && (pin->mask[i] || base[pos + i] == pin->bytes[i]); ++i) {
        }
        if (i == pin->len) {
            if (*hits == 0) first = (unsigned)(UINT_PTR)(base + pos);
            if (++*hits >= 2) return first;
        }
    }
    return first;
}

static int hd_resolve(HMODULE exe) {
    const unsigned char *base = (const unsigned char *)exe;
    const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    unsigned loc[HDA_PIN_COUNT], p, e, k;
    int have[HDA_SITE_COUNT];
    for (p = 0; p < HDA_PIN_COUNT; ++p) {
        unsigned hits = 0, at = 0;
        for (k = 0; k < nt->FileHeader.NumberOfSections && hits < 2; ++k) {
            unsigned h = 0, size, found;
            if (!(s[k].Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
            size = s[k].Misc.VirtualSize ? s[k].Misc.VirtualSize : s[k].SizeOfRawData;
            if (s[k].SizeOfRawData < size) size = s[k].SizeOfRawData;
            found = hd_scan(base + s[k].VirtualAddress, size, &HDA_PINS[p], &h);
            if (h) {
                if (!hits) at = found;
                hits += h;
            }
        }
        if (hits != 1) return 0;
        loc[p] = at;
    }
    for (k = 0; k < HDA_SITE_COUNT; ++k) have[k] = 0;
    for (e = 0; e < sizeof HDA_EVIDENCE / sizeof HDA_EVIDENCE[0]; ++e) {
        const HdaEvidence *ev = &HDA_EVIDENCE[e];
        unsigned at = loc[ev->pin] + ev->offset, v = ev->kind == 'L' ? at : at + 4 + *(const unsigned *)(UINT_PTR)at;
        if (have[ev->site] && g_sites[ev->site] != v) return 0;
        g_sites[ev->site] = v;
        have[ev->site] = 1;
    }
    for (k = 0; k < HDA_SITE_COUNT; ++k) {
        if (!have[k]) return 0;
    }
    return 1;
}

/* The import slot behind a proved thunk (jmp dword ptr [slot]) must be the slot of that name. */
static int hd_thunk_slot(unsigned thunk, void **slot) {
    const unsigned char *t = (const unsigned char *)(UINT_PTR)thunk;
    return t[0] == 0xFF && t[1] == 0x25 && *(void ***)(t + 2) == slot;
}

/* GetImage, at the first frame (every companion of the executable's loader has resolved its pins by then). */
static void hd_hook_text(void) {
    void *t;
    g_text_tried = 1;
    __try {
        t = hd_trampoline(HDA_HOOK_GET_IMAGE);
        if (t != NULL) {
            g_image_next = (hd_image_fn)t;
            if (hd_jump(g_sites[HDA_SITE_GET_IMAGE], (const void *)hd_get_image)) B200HdArt_Status.text = 1;
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
}

/* ---- the frame -------------------------------------------------------------------------------------------------- */

static int __cdecl hd_update(void *texture, const void *rect, const void *pixels, int pitch) {
    if (g_showing && !ua_failed && rect == NULL && g_screen != NULL && pixels == UA_PIXELS(g_screen)) {
        return 0;   /* the 4x picture is made from the screen itself: SDL's copy is not needed this frame */
    }
    return g_update_next(texture, rect, pixels, pitch);
}

static HWND hd_window(void) {
    HMODULE sdl;
    hd_window_from_id_fn from_id;
    hd_wm_info_fn wm_info;
    unsigned char info[64];
    void *found = NULL;
    unsigned id;
    int windows = 0;
    if (g_hwnd != NULL) return g_hwnd;
    sdl = GetModuleHandleA("SDL2.dll");
    from_id = sdl ? (hd_window_from_id_fn)GetProcAddress(sdl, "SDL_GetWindowFromID") : NULL;
    wm_info = sdl ? (hd_wm_info_fn)GetProcAddress(sdl, "SDL_GetWindowWMInfo") : NULL;
    if (from_id == NULL || wm_info == NULL) return NULL;
    for (id = 1; id <= 64; ++id) {
        void *w = from_id(id);
        if (w != NULL) {
            ++windows;
            found = w;
        }
    }
    if (windows != 1) return NULL;
    memset(info, 0, sizeof info);
    info[0] = 2;
    info[2] = 3;
    if (!wm_info(found, info)) return NULL;
    g_hwnd = *(HWND *)(info + 8);
    return g_hwnd;
}

/* The 4x picture shown at Sharp's own rectangle; 0 when Sharp is to draw this frame. */
static int hd_show(void) {
    RECT rc;
    int x, y, w, h;
    HWND hwnd = hd_window();
    if (hwnd == NULL || g_screen == NULL || !g_sharp_rect(&x, &y, &w, &h) || w <= 0 || h <= 0) return 0;
    if (!GetClientRect(hwnd, &rc) || rc.right <= 0 || rc.bottom <= 0) return 0;
    if (!hd_screen(g_screen)) return 0;
    if (!ua_live && !ua_start()) return 0;
    if (!ua_show(hwnd, rc.right, rc.bottom, x, y, w, h, 1)) return -1;
    return 1;
}

static void __cdecl hd_present(void *renderer) {
    if (!ua_failed) {
        int shown = 0;
        if (!g_text_tried) hd_hook_text();
        __try {
            shown = hd_show();
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            shown = -1;
        }
        if (shown > 0) {
            g_showing = 1;
            ++B200HdArt_Status.frames;
            return;
        }
        g_showing = 0;
        if (shown < 0) {
            ua_fail();   /* for the session: Sharp's AI 4K Filter draws from now on */
            B200HdArt_Status.failed = 1;
        }
    }
    g_present_next(renderer);
}

/* For vf2fsmouse_b200.dll: the picture's rectangle in the window while the 4x picture is shown (Sharp's own). */
__declspec(dllexport) int __cdecl B200HdArt_Rect(int *x, int *y, int *w, int *h) {
    if (!g_showing || ua_failed || g_sharp_rect == NULL) return 0;
    return g_sharp_rect(x, y, w, h);
}

/* For vf2skin_b200.dll (the game's thread): `surface` is its toned copy (tone 1..99) of the loaded sheet `base` from
   (bx, by) on, so its art is the sheet's art toned (the kit's ua_toned, from the hd_mask / hd_lut / hd_cells files
   beside the art); base NULL: Skin Tones frees `surface` itself, past the exe's SDL_FreeSurface, so it is forgotten. */
__declspec(dllexport) void __cdecl B200HdArt_Toned(void *surface, void *base, int tone, int bx, int by) {
    if (!g_installed || surface == NULL) return;
    if (base == NULL) {
        ua_forget(surface);
        return;
    }
    ua_toned(surface, base, tone, bx, by);
}

/* ---- start ------------------------------------------------------------------------------------------------------ */

static int hd_install(void) {
    HMODULE sdl = GetModuleHandleA("SDL2.dll"), exe = GetModuleHandleW(NULL), sharp, skin;
    hd_get_version_fn version;
    unsigned char v[3] = {0, 0, 0};
    unsigned blit_entry;
    hd_chain_fn chain = NULL;
    void *ex_t = NULL, *fill_t, *loader_t;
    if (sdl == NULL || exe == NULL) return 0;
    version = (hd_get_version_fn)GetProcAddress(sdl, "SDL_GetVersion");
    if (version == NULL) return 0;
    version(v);
    if (v[0] != 2 || v[1] != 0 || v[2] != 3) return 0;
    sharp = GetModuleHandleW(L"vf2sharp_b200.dll");
    g_sharp_rect = sharp ? (hd_rect_fn)GetProcAddress(sharp, "B200SharpPicture_Rect") : NULL;
    if (g_sharp_rect == NULL) return 0;
    ua_fn.lock = (int(__cdecl *)(void *))GetProcAddress(sdl, "SDL_LockSurface");
    ua_fn.unlock = (void(__cdecl *)(void *))GetProcAddress(sdl, "SDL_UnlockSurface");
    ua_fn.get_blend = (int(__cdecl *)(void *, int *))GetProcAddress(sdl, "SDL_GetSurfaceBlendMode");
    ua_fn.get_color_key = (int(__cdecl *)(void *, unsigned int *))GetProcAddress(sdl, "SDL_GetColorKey");
    ua_fn.get_alpha_mod = (int(__cdecl *)(void *, unsigned char *))GetProcAddress(sdl, "SDL_GetSurfaceAlphaMod");
    ua_fn.get_color_mod = (int(__cdecl *)(void *, unsigned char *, unsigned char *, unsigned char *))GetProcAddress(
        sdl, "SDL_GetSurfaceColorMod");
    if (ua_fn.lock == NULL || ua_fn.unlock == NULL || ua_fn.get_blend == NULL || ua_fn.get_color_key == NULL ||
        ua_fn.get_alpha_mod == NULL || ua_fn.get_color_mod == NULL) {
        return 0;
    }
    if (!hd_resolve(exe)) return 0;
    /* the import slots: SDL's own (the blit and the free), Sharp's wrappers (the frame) */
    g_blit_slot = hd_import(exe, "SDL_UpperBlit");
    g_free_slot = hd_import(exe, "SDL_FreeSurface");
    g_update_slot = hd_import(exe, "SDL_UpdateTexture");
    g_present_slot = hd_import(exe, "SDL_RenderPresent");
    if (g_blit_slot == NULL || g_free_slot == NULL || g_update_slot == NULL || g_present_slot == NULL) return 0;
    if (!hd_thunk_slot(g_sites[HDA_SITE_UPPER_BLIT_THUNK], g_blit_slot)) return 0;
    if (*g_blit_slot != (void *)GetProcAddress(sdl, "SDL_UpperBlit") ||
        *g_free_slot != (void *)GetProcAddress(sdl, "SDL_FreeSurface") || !hd_inside(sharp, *g_update_slot) ||
        !hd_inside(sharp, *g_present_slot)) {
        return 0;
    }
    /* the trampolines; every stolen run checked before anything is written */
    g_tramp = (unsigned char *)VirtualAlloc(NULL, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
    if (g_tramp == NULL) return 0;
    fill_t = hd_trampoline(HDA_HOOK_FILL);
    loader_t = hd_trampoline(HDA_HOOK_LOADER);
    if (fill_t == NULL || loader_t == NULL) return 0;
    blit_entry = g_sites[HDA_SITE_BLIT];
    skin = GetModuleHandleW(L"vf2skin_b200.dll");
    if (*(const unsigned char *)(UINT_PTR)blit_entry == 0xE9) {
        /* Skin Tones' jump: go between it and the game, or leave the scaled draws to the screen's check */
        unsigned target = blit_entry + 5 + *(const unsigned *)(UINT_PTR)(blit_entry + 1);
        if (skin != NULL && hd_inside(skin, (const void *)(UINT_PTR)target)) {
            chain = (hd_chain_fn)GetProcAddress(skin, "B200Skin_ChainBlit");
        }
    } else {
        ex_t = hd_trampoline(HDA_HOOK_BLIT);
        if (ex_t == NULL) return 0;
    }
    /* all checked: write */
    g_fill_next = (hd_fill_fn)fill_t;
    g_loader_next = (hd_loader_fn)loader_t;
    g_blit_next = (hd_blit_fn)*g_blit_slot;
    g_free_next = (hd_free_fn)*g_free_slot;
    g_update_next = (hd_update_fn)*g_update_slot;
    g_present_next = (hd_present_fn)*g_present_slot;
    if (!hd_jump(g_sites[HDA_SITE_LOADER], (const void *)hd_loader) ||
        !hd_jump(g_sites[HDA_SITE_FILL], (const void *)hd_fill)) {
        return 0;
    }
    if (ex_t != NULL) {
        g_ex_next = (hd_ex_fn)ex_t;
        if (hd_jump(blit_entry, (const void *)hd_blit_ex)) B200HdArt_Status.chained = 2;
    } else if (chain != NULL) {
        void *previous = chain((void *)hd_blit_ex);
        if (previous != NULL) {
            g_ex_next = (hd_ex_fn)previous;
            B200HdArt_Status.chained = 1;
        }
    }
    hd_set_slot(g_blit_slot, (void *)hd_upper_blit);
    hd_set_slot(g_free_slot, (void *)hd_free);
    hd_set_slot(g_update_slot, (void *)hd_update);
    hd_set_slot(g_present_slot, (void *)hd_present);
    return 1;
}

/* Called once by vf2outfits_b200.dll right after vf2sharp_b200.dll (theGame::Init, the game's own thread), only while
   this file is beside it.  1 when installed; 0 (Sharp's AI 4K Filter alone) otherwise. */
__declspec(dllexport) int __cdecl B200HdArt_Startup(void) {
    if (g_installed) return 1;
    __try {
        g_installed = ua_size(HDA_SCREEN_W, HDA_SCREEN_H) && ua_chosen(g_self) && hd_install();
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        g_installed = 0;
    }
    B200HdArt_Status.installed = (unsigned)g_installed;
    return g_installed;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        g_self = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
