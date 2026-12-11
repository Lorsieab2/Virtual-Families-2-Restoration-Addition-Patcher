/* sharp_picture_harness -- vf2sharp_b200.dll (Sharp Full Screen Picture, the AI 4K Filter) with Virtual Families 2's own
   frame code, the game's own SDL2.dll and Direct3D, before any live test.

   Ported from the Virtual Families 1 Fun Patcher's native/vf1sharp/sharp_picture_harness.c, itself the Virtual
   Villagers Fun Patcher's native/vvfp_sharp_picture/sharp_picture_harness.c (feat/4k-filter): the same steps and
   checks, for Virtual Families 2.

   usage: sharp_picture_harness.exe <SDL2.dll folder> <game exe> <companion test DLL> <frame.argb> <out prefix>
                                    fixed|refused [stretch|bars[:<strength 0..100>|:pixel-sharp]]
                                    [<vf2fsmouse_b200 test DLL>]

   The game's executable (a copy of a B200 executable the patcher made) is mapped at its own base, 0x400000 (no
   relocation is needed there); its SDL2.dll imports are bound to the real SDL2.dll.  A window is made as
   ldwGameWindowImpl's constructor makes it (SDL_CreateWindow 1024x768 resizable, SDL_CreateRenderer(-1, 0), the
   ARGB8888 streaming texture, the logical size), through the mapped game's imports, HIDDEN (nobody sees it; Direct3D
   draws to a hidden window as to a shown one).  Then the companion's test build is started, as vf2outfits_b200.dll
   starts it once that window exists.  Then the game's OWN frame code runs, unchanged, as machine code: the part of
   ldwGameWindowImpl's frame from the SDL_UpdateTexture call's arguments to the stack clean-up after
   SDL_RenderPresent, found by the companion's own proof (B200SharpPicture_TestFrameSite), with a stand-in for the
   game's window object and a surface holding <frame.argb> -- so SDL_UpdateTexture, SDL_RenderClear, SDL_RenderCopy
   and SDL_RenderPresent are the game's own calls through its imports.  (The harness's mapped copy gets a `ret` after
   that stack clean-up, so the rest of the game's frame, which needs the whole game, is not run.)

     fixed    installed; the picture the companion drew (its test build keeps a copy) is compared with the CPU
              reference of the same filter (vv4k_filters.c) in the game's 1024x768 window, in a screen-size window
              and, after the step-down, at 2x; the picture's rectangle; a click on a black bar is dropped and one on
              the picture is not; the game's window size is the game's.  With the vf2fsmouse_b200 test DLL, the mouse
              maps onto the sharp picture.  The pictures are written to <out prefix>.<state>.<w>x<h>.argb.
     refused  one more call of the SDL_UpdateTexture thunk written into the mapped copy: nothing installed.
   "Sharp Picture.ini" beside the companion is written first (the picture kit's styles.ini_text): Style=ai-4k,
   Stretch=1 with "stretch" (else 0), Strength=<strength> (100 when none is given: the AI 4K Filter alone, as before
   picture kit v5, which the CPU reference is).  With ":pixel-sharp", Style=pixel-sharp.  The CPU reference is
   checked only for the AI 4K Filter at Strength 100; other strengths and Pixel-Sharp only write their pictures (the
   test compares them: 0 is Pixel-Sharp, 50 halfway between 0 and 100).

   Prints "ok <check>" / "FAIL <check>" and "== N check(s), M failure(s) ==".  Exit code 0 only with no failure. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vv4k_filters.h"

typedef int(__cdecl *init_fn)(unsigned int);
typedef void *(__cdecl *create_window_fn)(const char *, int, int, int, int, unsigned int);
typedef void *(__cdecl *create_renderer_fn)(void *, int, unsigned int);
typedef void *(__cdecl *create_texture_fn)(void *, unsigned int, int, int, int);
typedef int(__cdecl *hint_fn)(const char *, const char *);
typedef int(__cdecl *logical_fn)(void *, int, int);
typedef int(__cdecl *poll_fn)(void *);
typedef int(__cdecl *wm_info_fn)(void *, void *);
typedef void(__cdecl *window_xy_fn)(void *, int, int);
typedef void(__cdecl *get_xy_fn)(void *, int *, int *);
typedef void(__cdecl *quit_fn)(void);
typedef int(__cdecl *startup_fn)(void);
typedef int(__cdecl *installed_fn)(void);
typedef void(__cdecl *use_module_fn)(HMODULE);
typedef void(__cdecl *void_fn)(void);
typedef int(__cdecl *rect_fn)(int *, int *, int *, int *);
typedef int(__cdecl *picture_fn)(unsigned int *, int, int *, int *, int *);
typedef void(__cdecl *convert_fn)(int, int *, int *);
typedef unsigned int(__cdecl *frame_site_fn)(HMODULE);

#define GAME_W 1024
#define GAME_H 768

static HMODULE g_sdl;
static unsigned char *g_image;
static int g_checks, g_failures;

static void check(int condition, const char *name) {
    ++g_checks;
    if (!condition) {
        ++g_failures;
    }
    printf("%s %s\n", condition ? "ok" : "FAIL", name);
}

static void __stdcall unexpected_import(void) {
    printf("FAIL the game's code called an import other than SDL2.dll's\n");
    ExitProcess(20);
}

static int map_game(const char *path) {
    HANDLE file = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    DWORD size, got;
    unsigned char *raw;
    IMAGE_NT_HEADERS *nt;
    IMAGE_SECTION_HEADER *section;
    IMAGE_IMPORT_DESCRIPTOR *d;
    int i;
    if (file == INVALID_HANDLE_VALUE) {
        return 0;
    }
    size = GetFileSize(file, NULL);
    raw = (unsigned char *)malloc(size);
    if (raw == NULL || !ReadFile(file, raw, size, &got, NULL) || got != size) {
        CloseHandle(file);
        return 0;
    }
    CloseHandle(file);
    nt = (IMAGE_NT_HEADERS *)(raw + ((IMAGE_DOS_HEADER *)raw)->e_lfanew);
    g_image = (unsigned char *)VirtualAlloc((void *)(UINT_PTR)nt->OptionalHeader.ImageBase,
                                            nt->OptionalHeader.SizeOfImage, MEM_COMMIT, PAGE_EXECUTE_READWRITE);
    if (g_image != (unsigned char *)(UINT_PTR)nt->OptionalHeader.ImageBase) {
        printf("FAIL the game's base is taken in this process\n");
        return 0;
    }
    memcpy(g_image, raw, nt->OptionalHeader.SizeOfHeaders);
    section = IMAGE_FIRST_SECTION(nt);
    for (i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        memcpy(g_image + section[i].VirtualAddress, raw + section[i].PointerToRawData,
               min(section[i].SizeOfRawData,
                   section[i].Misc.VirtualSize ? section[i].Misc.VirtualSize : section[i].SizeOfRawData));
    }
    free(raw);
    nt = (IMAGE_NT_HEADERS *)(g_image + ((IMAGE_DOS_HEADER *)g_image)->e_lfanew);
    for (d = (IMAGE_IMPORT_DESCRIPTOR *)(g_image +
                                         nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress);
         d->Name != 0; ++d) {
        int sdl = lstrcmpiA((const char *)(g_image + d->Name), "SDL2.dll") == 0;
        IMAGE_THUNK_DATA *names = (IMAGE_THUNK_DATA *)(g_image + d->OriginalFirstThunk);
        IMAGE_THUNK_DATA *slots = (IMAGE_THUNK_DATA *)(g_image + d->FirstThunk);
        for (; names->u1.AddressOfData != 0; ++names, ++slots) {
            void *target = (void *)unexpected_import;
            if (sdl && !IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal)) {
                const char *name = (const char *)((IMAGE_IMPORT_BY_NAME *)(g_image + names->u1.AddressOfData))->Name;
                target = (void *)GetProcAddress(g_sdl, name);
                if (target == NULL) {
                    printf("FAIL SDL2.dll has no %s\n", name);
                    return 0;
                }
            }
            slots->u1.Function = (DWORD)(UINT_PTR)target;
        }
    }
    return 1;
}

static void **game_import(const char *name) {
    IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)(g_image + ((IMAGE_DOS_HEADER *)g_image)->e_lfanew);
    IMAGE_IMPORT_DESCRIPTOR *d;
    for (d = (IMAGE_IMPORT_DESCRIPTOR *)(g_image +
                                         nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress);
         d->Name != 0; ++d) {
        IMAGE_THUNK_DATA *names = (IMAGE_THUNK_DATA *)(g_image + d->OriginalFirstThunk);
        IMAGE_THUNK_DATA *slots = (IMAGE_THUNK_DATA *)(g_image + d->FirstThunk);
        if (lstrcmpiA((const char *)(g_image + d->Name), "SDL2.dll") != 0) {
            continue;
        }
        for (; names->u1.AddressOfData != 0; ++names, ++slots) {
            if (!IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal) &&
                strcmp((const char *)((IMAGE_IMPORT_BY_NAME *)(g_image + names->u1.AddressOfData))->Name, name) == 0) {
                return (void **)&slots->u1.Function;
            }
        }
    }
    printf("FAIL the game imports no %s\n", name);
    ExitProcess(21);
}

/* The game's frame code from the SDL_UpdateTexture call's arguments to the stack clean-up after SDL_RenderPresent:
   esi is ldwGameWindowImpl (+0x30 the picture surface, +0x34 the renderer, +0x3C the texture). */
static unsigned int g_frame_start;
static void run_frame(void *self) {
    unsigned int start = g_frame_start;
    __asm {
        push esi
        mov esi, self
        call start
        pop esi
    }
}

static unsigned char g_object[0x100];   /* the game's window object, as far as the frame routine looks */
static unsigned char g_surface[0x40];   /* an SDL_Surface: +0x10 pitch, +0x14 pixels */
static poll_fn s_poll;
static HWND g_hwnd;

static void drain(void) {
    unsigned char event[64];
    MSG message;
    while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE)) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    while (s_poll(event)) {
    }
}

/* A left press and release at window pixel (x, y), sent to the harness's own hidden window (no real input): 1 when
   SDL queued the press for the game. */
static int click_reaches_game(int x, int y) {
    unsigned char event[64];
    int pressed = 0;
    drain();
    SendMessageW(g_hwnd, WM_MOUSEMOVE, 0, MAKELPARAM(x, y));
    SendMessageW(g_hwnd, WM_LBUTTONDOWN, MK_LBUTTON, MAKELPARAM(x, y));
    SendMessageW(g_hwnd, WM_LBUTTONUP, 0, MAKELPARAM(x, y));
    while (s_poll(event)) {
        if (*(unsigned int *)event == 0x401u) {
            pressed = 1;
        }
    }
    return pressed;
}

/* Run the game's frame code a few times; compare the companion's picture with the CPU reference. */
static int g_reference = 1;   /* 0: another strength or Pixel-Sharp; the CPU reference is not this picture */
static int g_pixel_sharp;     /* Pixel-Sharp: one pass, no 2x/4x stages (sp_render reports 0) */

static void compare(const char *label, picture_fn picture, const vv4k_image *frame, const char *prefix, int stretch,
                    int want_stages) {
    static unsigned int buffer[4096 * 2400];
    int w = 0, h = 0, stages = 0, i, worst = 0, cw, ch;
    long long over = 0;
    RECT client;
    vv4k_image reference;
    char name[256], path[MAX_PATH * 2];
    FILE *file;
    for (i = 0; i < 4; ++i) {
        run_frame(g_object);
        drain();
    }
    GetClientRect(g_hwnd, &client);
    cw = client.right;
    ch = client.bottom;
    if (!picture(buffer, (int)(sizeof buffer / sizeof buffer[0]), &w, &h, &stages)) {
        sprintf_s(name, sizeof name, "%s: the companion drew a picture", label);
        check(0, name);
        return;
    }
    sprintf_s(name, sizeof name, "%s: the picture is the window's size (%dx%d, the window %dx%d), %s", label, w, h, cw,
              ch, stages == 2 ? "4x" : (stages == 1 ? "2x" : "one pass"));
    if (g_pixel_sharp) {
        want_stages = 0;
        check(stages == 0, "Pixel-Sharp: one pass");
    }
    if (want_stages < 0) {
        /* 4x exactly when the picture is shown more than twice its size */
        int fx, fy, fw, fh;
        if (stretch) {
            fw = cw;
            fh = ch;
        } else {
            vv4k_fit_rect(frame->width, frame->height, cw, ch, &fx, &fy, &fw, &fh);
        }
        want_stages = fw > 2 * frame->width && fh > 2 * frame->height ? 2 : 1;
    }
    check(w == cw && h == ch && (want_stages == 0 || stages == want_stages), name);
    if (vv4k_alloc(&reference, w, h) != 0) {
        return;
    }
    {
        int fx, fy, fw, fh;
        int k;
        for (k = 0; k < w * h; ++k) {
            reference.pixels[k] = 0xFF000000u;
        }
        if (stretch) {
            fx = fy = 0;
            fw = w;
            fh = h;
        } else {
            vv4k_fit_rect(frame->width, frame->height, w, h, &fx, &fy, &fw, &fh);
        }
        if (stages == 2) {
            vv4k_image x2, x4;
            vv4k_edge_directed_2x(frame, &x2);
            vv4k_edge_directed_2x(&x2, &x4);
            vv4k_fit_catmull_rom(&x4, frame->width, frame->height, 4.0, -1.5, &reference, fx, fy, fw, fh);
            vv4k_free(&x2);
            vv4k_free(&x4);
        } else {
            vv4k_image x2;
            vv4k_edge_directed_2x(frame, &x2);
            vv4k_fit_catmull_rom(&x2, frame->width, frame->height, 2.0, -0.5, &reference, fx, fy, fw, fh);
            vv4k_free(&x2);
        }
    }
    for (i = 0; i < w * h; ++i) {
        unsigned int a = buffer[i], b = reference.pixels[i];
        int c, d = 0;
        for (c = 0; c < 24; c += 8) {
            int e = abs((int)((a >> c) & 0xFF) - (int)((b >> c) & 0xFF));
            if (e > d) d = e;
        }
        if (d > worst) worst = d;
        if (d > 2) ++over;
    }
    sprintf_s(name, sizeof name, "%s: the picture is the filter's (largest difference %d/255, %.4f%% of pixels over 2)",
              label, worst, 100.0 * (double)over / ((double)w * h));
    if (g_reference) {
        check(worst <= 8 && over * 1000 < (long long)w * h, name);
    } else {
        printf("   %s: largest difference from the AI 4K Filter at Strength 100: %d/255\n", label, worst);
    }
    sprintf_s(path, sizeof path, "%s.%s.%dx%d.argb", prefix, label, w, h);
    if (fopen_s(&file, path, "wb") == 0 && file != NULL) {
        fwrite(buffer, 4, (size_t)w * h, file);
        fclose(file);
    }
    vv4k_free(&reference);
}

/* vf2fsmouse_b200.dll's conversion (window -> game) of window pixel (x, y). */
static void to_game(convert_fn convert, int x, int y, int *gx, int *gy) {
    *gx = x;
    *gy = y;
    convert(1, gx, gy);
}

static void mouse_checks(const char *label, convert_fn convert, rect_fn rect, int stretch) {
    int x, y, w, h, gx, gy, cw, ch;
    char name[200];
    RECT client;
    GetClientRect(g_hwnd, &client);
    cw = client.right;
    ch = client.bottom;
    if (!rect(&x, &y, &w, &h)) {
        sprintf_s(name, sizeof name, "%s: the sharp picture's rectangle is there for the mouse", label);
        check(0, name);
        return;
    }
    to_game(convert, x + w / 2, y + h / 2, &gx, &gy);
    sprintf_s(name, sizeof name, "%s: the mouse in the middle of the sharp picture is the game's middle (%d,%d)", label,
              gx, gy);
    check(abs(gx - GAME_W / 2) <= 1 && abs(gy - GAME_H / 2) <= 1, name);
    to_game(convert, x + w - 1, y + h - 1, &gx, &gy);
    sprintf_s(name, sizeof name, "%s: the picture's last pixel is the game's last (%d,%d)", label, gx, gy);
    check(gx == GAME_W - 1 && gy == GAME_H - 1, name);
    to_game(convert, x, y, &gx, &gy);
    sprintf_s(name, sizeof name, "%s: the picture's first pixel is the game's first (%d,%d)", label, gx, gy);
    check(gx == 0 && gy == 0, name);
    if (!stretch && x > 2) {
        to_game(convert, x / 2, ch / 2, &gx, &gy);
        sprintf_s(name, sizeof name, "%s: the mouse over the left bar is the picture's left edge (%d,%d)", label, gx,
                  gy);
        check(gx == 0, name);
    }
    {
        /* game -> window -> game: the pointer warp lands on the same picture pixel */
        int px = 123, py = 456, wx, wy;
        wx = px;
        wy = py;
        convert(0, &wx, &wy);
        to_game(convert, wx, wy, &gx, &gy);
        sprintf_s(name, sizeof name, "%s: the pointer warp lands on the same picture pixel (%d,%d -> %d,%d -> %d,%d)",
                  label, px, py, wx, wy, gx, gy);
        check(gx == px && gy == py && wx >= x && wx < x + w && wy >= y && wy < y + h, name);
    }
    (void)cw;
}

/* ---- still frames: a frame identical to the one on screen is not drawn again ---------------------------------------- */

typedef int(__cdecl *draws_fn)(void);
static unsigned int g_still_buffer[4096 * 2400];
static unsigned int g_still_first[4096 * 2400];

/* The largest color difference between the companion's last picture (g_still_buffer) and the CPU reference of
   `frame` (2x). */
static int still_worst(const vv4k_image *frame, int w, int h, int stretch) {
    vv4k_image reference, x2;
    int fx, fy, fw, fh, i, worst = 0;
    if (vv4k_alloc(&reference, w, h) != 0) {
        return 255;
    }
    for (i = 0; i < w * h; ++i) {
        reference.pixels[i] = 0xFF000000u;
    }
    if (stretch) {
        fx = fy = 0;
        fw = w;
        fh = h;
    } else {
        vv4k_fit_rect(frame->width, frame->height, w, h, &fx, &fy, &fw, &fh);
    }
    vv4k_edge_directed_2x(frame, &x2);
    vv4k_fit_catmull_rom(&x2, frame->width, frame->height, 2.0, -0.5, &reference, fx, fy, fw, fh);
    vv4k_free(&x2);
    for (i = 0; i < w * h; ++i) {
        unsigned int a = g_still_buffer[i], b = reference.pixels[i];
        int c;
        for (c = 0; c < 24; c += 8) {
            int e = abs((int)((a >> c) & 0xFF) - (int)((b >> c) & 0xFF));
            if (e > worst) worst = e;
        }
    }
    vv4k_free(&reference);
    return worst;
}

/* One game frame of `frame`: `want_draw` says whether the companion must draw it (1) or keep the picture on screen
   (0); either way the picture on screen must be the filter's picture of `frame`. */
static void still_step(const char *label, picture_fn picture, draws_fn draws, const vv4k_image *frame, int stretch,
                       int want_draw) {
    char name[256];
    int before = draws(), drew, w = 0, h = 0, stages = 0, worst;
    run_frame(g_object);
    drain();
    drew = draws() - before;
    sprintf_s(name, sizeof name, "still frames, %s: %s (%d drawn)", label, want_draw ? "drawn" : "not drawn again",
              drew);
    check(want_draw ? drew == 1 : drew == 0, name);
    if (!picture(g_still_buffer, (int)(sizeof g_still_buffer / sizeof g_still_buffer[0]), &w, &h, &stages)) {
        check(0, "still frames: the companion drew a picture");
        return;
    }
    if (g_reference && stages == 1) {
        worst = still_worst(frame, w, h, stretch);
        sprintf_s(name, sizeof name,
                  "still frames, %s: the picture on screen is this frame's (largest difference %d/255)", label, worst);
        check(worst <= 8, name);
    }
}

static void fill(vv4k_image *frame, int x0, int y0, int x1, int y1, unsigned int color) {
    int x, y;
    for (y = y0; y < y1; ++y) {
        for (x = x0; x < x1; ++x) {
            frame->pixels[y * frame->width + x] = color;
        }
    }
}

/* A still screen, a popup opening and closing, the mouse pointer moving, an animation, and a long still stretch.
   `frame` is the game's picture surface: changed in place, then put back. */
static void still_frames(picture_fn picture, draws_fn draws, vv4k_image *frame, int stretch) {
    vv4k_image base;
    int i, w = 0, h = 0, stages = 0;
    char name[200];
    if (vv4k_alloc(&base, frame->width, frame->height) != 0) {
        return;
    }
    memcpy(base.pixels, frame->pixels, (size_t)frame->width * frame->height * 4);
    still_step("the window back to its size", picture, draws, frame, stretch, 1);   /* a new device */
    still_step("a still screen", picture, draws, frame, stretch, 0);
    picture(g_still_first, (int)(sizeof g_still_first / sizeof g_still_first[0]), &w, &h, &stages);
    for (i = 0; i < 4; ++i) {
        still_step("a still screen", picture, draws, frame, stretch, 0);
    }
    /* a popup opens: a panel with a border in the middle */
    fill(frame, 200, 150, 600, 450, 0xFF3A6EA5u);
    fill(frame, 210, 160, 590, 440, 0xFFF4EEDCu);
    still_step("a popup opens", picture, draws, frame, stretch, 1);
    still_step("the popup stays", picture, draws, frame, stretch, 0);
    still_step("the popup stays", picture, draws, frame, stretch, 0);
    /* the popup closes: the screen under it again */
    memcpy(frame->pixels, base.pixels, (size_t)frame->width * frame->height * 4);
    still_step("the popup closes", picture, draws, frame, stretch, 1);
    picture(g_still_buffer, (int)(sizeof g_still_buffer / sizeof g_still_buffer[0]), &w, &h, &stages);
    check(memcmp(g_still_buffer, g_still_first, (size_t)w * h * 4) == 0,
          "still frames: after the popup closes the picture is the first one, byte for byte");
    still_step("the screen stays", picture, draws, frame, stretch, 0);
    /* the mouse pointer (the game draws it into its picture) appears, moves one pixel, stops */
    fill(frame, 400, 300, 412, 319, 0xFFFFFFFFu);
    still_step("the mouse pointer appears", picture, draws, frame, stretch, 1);
    memcpy(frame->pixels, base.pixels, (size_t)frame->width * frame->height * 4);
    fill(frame, 401, 300, 413, 319, 0xFFFFFFFFu);
    still_step("the mouse pointer moves one pixel", picture, draws, frame, stretch, 1);
    still_step("the mouse pointer stops", picture, draws, frame, stretch, 0);
    /* an animation: a small part changes every frame */
    for (i = 0; i < 4; ++i) {
        fill(frame, 100 + 8 * i, 500, 108 + 8 * i, 508, 0xFF00C000u + (unsigned int)i * 0x10u);
        sprintf_s(name, sizeof name, "an animation, frame %d", i + 1);
        still_step(name, picture, draws, frame, stretch, 1);
    }
    /* only the picture's last pixel changes */
    frame->pixels[frame->width * frame->height - 1] ^= 0x00010101u;
    still_step("only the last pixel changes", picture, draws, frame, stretch, 1);
    /* a long still stretch: drawn again once in 31 frames, the same picture */
    {
        int before = draws();
        for (i = 0; i < 31; ++i) {
            run_frame(g_object);
            drain();
        }
        sprintf_s(name, sizeof name, "still frames: 31 still frames are drawn again once (%d)", draws() - before);
        check(draws() - before == 1, name);
    }
    memcpy(frame->pixels, base.pixels, (size_t)frame->width * frame->height * 4);
    still_step("back to the first screen", picture, draws, frame, stretch, 1);
    picture(g_still_buffer, (int)(sizeof g_still_buffer / sizeof g_still_buffer[0]), &w, &h, &stages);
    check(memcmp(g_still_buffer, g_still_first, (size_t)w * h * 4) == 0,
          "still frames: the first screen again is the first picture, byte for byte");
    vv4k_free(&base);
}

static int run(int argc, char **argv) {
    char path[MAX_PATH * 2];
    int fixed, stretch, installed, strength = 100, pixel_sharp = 0;
    HMODULE fix, mouse = NULL;
    startup_fn startup;
    installed_fn is_installed;
    use_module_fn use_module;
    void_fn step_down;
    rect_fn rect;
    picture_fn picture;
    frame_site_fn frame_site;
    convert_fn convert = NULL;
    init_fn s_init;
    window_xy_fn real_size;
    void *window, *renderer, *texture;
    unsigned char info[64];
    vv4k_image frame;
    FILE *file;

    {
        MEMORY_BASIC_INFORMATION mbi;
        VirtualQuery((void *)0x400000, &mbi, sizeof mbi);
        if (!(mbi.State == MEM_RESERVE && mbi.AllocationBase == (void *)0x400000)) {
            /* Windows maps its own data into low addresses while a process starts: start again, suspended, with
               0x400000 held for the game's executable, and pass on the exit code. */
            STARTUPINFOW si;
            PROCESS_INFORMATION pi;
            DWORD code = 1;
            if (GetEnvironmentVariableA("VF2_SHARP_PICTURE_CHILD", path, sizeof path) != 0) {
                printf("FAIL 0x400000 could not be held for the game\n");
                return 2;
            }
            SetEnvironmentVariableA("VF2_SHARP_PICTURE_CHILD", "1");
            memset(&si, 0, sizeof si);
            si.cb = sizeof si;
            si.dwFlags = STARTF_USESTDHANDLES;
            si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
            si.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
            si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
            if (!CreateProcessW(NULL, GetCommandLineW(), NULL, NULL, TRUE, CREATE_SUSPENDED, NULL, NULL, &si, &pi)) {
                printf("FAIL start the harness again (%lu)\n", GetLastError());
                return 2;
            }
            if (VirtualAllocEx(pi.hProcess, (void *)0x400000, 0x1000000, MEM_RESERVE, PAGE_EXECUTE_READWRITE) !=
                (void *)0x400000) {
                printf("FAIL hold 0x400000 in the started copy (%lu)\n", GetLastError());
                TerminateProcess(pi.hProcess, 2);
                return 2;
            }
            ResumeThread(pi.hThread);
            WaitForSingleObject(pi.hProcess, INFINITE);
            GetExitCodeProcess(pi.hProcess, &code);
            CloseHandle(pi.hThread);
            CloseHandle(pi.hProcess);
            return (int)code;
        }
    }
    if (argc < 7) {
        printf("usage: sharp_picture_harness <SDL2.dll folder> <game exe> <companion> <frame.argb> <out prefix>"
               " fixed|refused [stretch|bars[:<strength>|:pixel-sharp]] [<vf2fsmouse_b200 test DLL>]\n");
        return 2;
    }
    fixed = strcmp(argv[6], "fixed") == 0;
    stretch = argc > 7 && strncmp(argv[7], "stretch", 7) == 0;
    if (argc > 7 && strchr(argv[7], ':') != NULL) {
        const char *after = strchr(argv[7], ':') + 1;
        if (strcmp(after, "pixel-sharp") == 0) {
            pixel_sharp = 1;
        } else {
            strength = atoi(after);
        }
    }
    g_reference = !pixel_sharp && strength == 100;
    g_pixel_sharp = pixel_sharp;
    if (vv4k_alloc(&frame, GAME_W, GAME_H) != 0 || fopen_s(&file, argv[4], "rb") != 0 || file == NULL) {
        printf("FAIL read %s\n", argv[4]);
        return 3;
    }
    fread(frame.pixels, 4, (size_t)GAME_W * GAME_H, file);
    fclose(file);
    {
        /* "Sharp Picture.ini" beside the companion (the picture kit's styles.ini_text): Style, Stretch, Strength */
        char ini[MAX_PATH * 2], number[16], *slash;
        lstrcpynA(ini, argv[3], MAX_PATH);
        slash = strrchr(ini, '\\');
        if (slash != NULL) {
            lstrcpyA(slash + 1, "Sharp Picture.ini");
            DeleteFileA(ini);
            sprintf_s(number, sizeof number, "%d", strength);
            WritePrivateProfileStringA("Sharp Picture", "Style", pixel_sharp ? "pixel-sharp" : "ai-4k", ini);
            WritePrivateProfileStringA("Sharp Picture", "Stretch", stretch ? "1" : "0", ini);
            WritePrivateProfileStringA("Sharp Picture", "Strength", number, ini);
        }
    }
    sprintf_s(path, sizeof path, "%s\\SDL2.dll", argv[1]);
    g_sdl = LoadLibraryA(path);
    if (g_sdl == NULL || !map_game(argv[2])) {
        printf("FAIL load SDL2.dll or map %s\n", argv[2]);
        return 4;
    }
    fix = LoadLibraryA(argv[3]);
    startup = fix ? (startup_fn)GetProcAddress(fix, "B200SharpPicture_Startup") : NULL;
    is_installed = fix ? (installed_fn)GetProcAddress(fix, "B200SharpPicture_Installed") : NULL;
    use_module = fix ? (use_module_fn)GetProcAddress(fix, "B200SharpPicture_TestUseModule") : NULL;
    step_down = fix ? (void_fn)GetProcAddress(fix, "B200SharpPicture_TestStepDown") : NULL;
    rect = fix ? (rect_fn)GetProcAddress(fix, "B200SharpPicture_Rect") : NULL;
    picture = fix ? (picture_fn)GetProcAddress(fix, "B200SharpPicture_TestPicture") : NULL;
    frame_site = fix ? (frame_site_fn)GetProcAddress(fix, "B200SharpPicture_TestFrameSite") : NULL;
    if (!startup || !is_installed || !use_module || !step_down || !rect || !picture || !frame_site) {
        printf("FAIL companion exports\n");
        return 5;
    }
    use_module((HMODULE)g_image);
    {
        /* The frame code, as the companion proves it: its pushes before the SDL_UpdateTexture call, then the four
           calls, then `add esp, 0x28`. */
        static const unsigned char PUSHES[14] = {0x8B, 0x46, 0x30, 0xFF, 0x70, 0x10, 0xFF, 0x70, 0x14, 0x6A, 0x00,
                                                 0xFF, 0x76, 0x3C};
        unsigned int site = frame_site((HMODULE)g_image);
        unsigned char *s = (unsigned char *)(UINT_PTR)site;
        int i;
        check(site != 0, "the companion's proof finds the game's frame (one call of the SDL_UpdateTexture thunk, then "
                         "SDL_RenderClear, SDL_RenderCopy and SDL_RenderPresent)");
        if (site == 0 || memcmp(s - 14, PUSHES, 14) != 0 || s[0x27] != 0x83 || s[0x28] != 0xC4 || s[0x29] != 0x28) {
            printf("FAIL the frame code is not the one this harness knows\n");
            return 9;
        }
        g_frame_start = site - 14;
        if (!fixed) {
            /* one more caller of the SDL_UpdateTexture thunk, in the int3 padding after the frame function */
            unsigned char *pad = s + 0x2B;
            const unsigned char *thunk = s + 5 + *(const int *)(s + 1);
            for (i = 0; i < 0x400 && !(pad[0] == 0xCC && pad[1] == 0xCC && pad[2] == 0xCC && pad[3] == 0xCC &&
                                       pad[4] == 0xCC); ++i, ++pad) {
            }
            if (i == 0x400) {
                printf("FAIL no padding after the frame code\n");
                return 9;
            }
            pad[0] = 0xE8;
            *(int *)(pad + 1) = (int)(thunk - (pad + 5));
        }
    }
    s_poll = (poll_fn)GetProcAddress(g_sdl, "SDL_PollEvent");
    s_init = (init_fn)GetProcAddress(g_sdl, "SDL_Init");
    real_size = (window_xy_fn)GetProcAddress(g_sdl, "SDL_SetWindowSize");
    if (s_init(0x20u) != 0) {
        printf("FAIL SDL_Init\n");
        return 6;
    }
    /* As ldwGame's constructor: through the game's own imports; HIDDEN added so nobody sees it. */
    window = ((create_window_fn)*game_import("SDL_CreateWindow"))("sharp_picture_harness", 0x2FFF0000, 0x2FFF0000,
                                                                  GAME_W, GAME_H, 0x20u | 0x8u);
    renderer = window ? ((create_renderer_fn)*game_import("SDL_CreateRenderer"))(window, -1, 0) : NULL;
    texture = renderer ? ((create_texture_fn)*game_import("SDL_CreateTexture"))(renderer, 0x16362004u, 1, GAME_W,
                                                                                  GAME_H)
                       : NULL;
    if (texture == NULL) {
        printf("FAIL SDL window, renderer or texture\n");
        return 7;
    }
    ((hint_fn)*game_import("SDL_SetHint"))("SDL_RENDER_SCALE_QUALITY", "linear");
    ((logical_fn)*game_import("SDL_RenderSetLogicalSize"))(renderer, GAME_W, GAME_H);
    memset(info, 0, sizeof info);
    info[0] = 2;
    info[2] = 3;
    ((wm_info_fn)GetProcAddress(g_sdl, "SDL_GetWindowWMInfo"))(window, info);
    g_hwnd = *(HWND *)(info + 8);

    /* vf2outfits_b200.dll starts it now, from the executable's loader at theGame::Init */
    startup();
    installed = is_installed();
    check(installed == fixed, fixed ? "installed with the stock SDL 2.0.3 and game"
                                    : "nothing installed when the SDL_UpdateTexture thunk has one more caller");
    if (!fixed) {
        RECT client;
        GetClientRect(g_hwnd, &client);
        check(client.right == GAME_W && client.bottom == GAME_H, "refused: the game's window keeps its 1024x768");
        printf("== %d check(s), %d failure(s) ==\n", g_checks, g_failures);
        return g_failures ? 1 : 0;
    }
    if (argc > 8) {
        /* Fix Vanilla Game Bugs' mouse fix, started after this companion as vf2outfits_b200.dll starts it */
        typedef int(__cdecl *fm_startup_fn)(void);
        mouse = LoadLibraryA(argv[8]);
        if (mouse == NULL || GetProcAddress(mouse, "B200FullscreenMouse_TestUseModule") == NULL) {
            printf("FAIL load the vf2fsmouse_b200 test DLL\n");
            return 8;
        }
        ((use_module_fn)GetProcAddress(mouse, "B200FullscreenMouse_TestUseModule"))((HMODULE)g_image);
        check(((fm_startup_fn)GetProcAddress(mouse, "B200FullscreenMouse_Startup"))() == 1,
              "vf2fsmouse_b200.dll installed beside it");
        convert = (convert_fn)GetProcAddress(mouse, "B200FullscreenMouse_TestConvert");
    }
    {
        RECT client;
        char name[160];
        GetClientRect(g_hwnd, &client);
        sprintf_s(name, sizeof name, "the window is the game's own 1024x768 (the Virtual Villagers games' size): %ldx%ld",
                  client.right, client.bottom);
        check(client.right == 1024 && client.bottom == 768, name);
    }
    /* ldwGameWindowImpl and its picture surface, as far as the frame code reads them */
    *(void **)(g_object + 0x30) = g_surface;
    *(void **)(g_object + 0x34) = renderer;
    *(void **)(g_object + 0x38) = window;
    *(void **)(g_object + 0x3C) = texture;
    *(int *)(g_surface + 0x10) = GAME_W * 4;
    *(void **)(g_surface + 0x14) = frame.pixels;

    /* The harness's copy only, once both companions have proved the game: return after the stack clean-up. */
    ((unsigned char *)(UINT_PTR)g_frame_start)[14 + 0x2A] = 0xC3;
    compare("window", picture, &frame, argv[5], stretch, 1);
    {
        int x, y, w, h, cw, ch;
        char name[200];
        RECT client;
        GetClientRect(g_hwnd, &client);
        cw = client.right;
        ch = client.bottom;
        check(rect(&x, &y, &w, &h) && (stretch ? (x == 0 && y == 0 && w == cw && h == ch)
                                               : (h == ch && abs(w * GAME_H - h * GAME_W) <= GAME_H &&
                                                  x == (cw - w) / 2)),
              stretch ? "window: the picture fills the window (stretch)" : "window: the picture's rectangle");
        if (!stretch && x > 2) {
            check(!click_reaches_game(x / 2, ch / 2), "window: a click on a black bar does nothing");
        }
        check(click_reaches_game(cw / 2, ch / 2), "window: a click on the picture reaches the game");
        sprintf_s(name, sizeof name, "window: rectangle %d,%d %dx%d", x, y, w, h);
        printf("   %s\n", name);
        if (convert != NULL) {
            mouse_checks("window", convert, rect, stretch);
        }
    }
    /* Full screen's size: the window made exactly the screen's size, still hidden (the game's full screen would show
       it on the person's screen).  SDL's own SetWindowSize, not the game's import. */
    real_size(window, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN));
    drain();
    compare("screen", picture, &frame, argv[5], stretch, -1);
    {
        int x, y, w, h;
        RECT client;
        GetClientRect(g_hwnd, &client);
        check(client.right == GetSystemMetrics(SM_CXSCREEN) && client.bottom > 2 * GetSystemMetrics(SM_CYSCREEN) / 3,
              "screen-size window: as wide as the screen (Windows keeps its frame on the screen)");
        if (rect(&x, &y, &w, &h)) {
            printf("   fullscreen: rectangle %d,%d %dx%d of %ldx%ld\n", x, y, w, h, client.right, client.bottom);
            if (!stretch && x > 2) {
                check(!click_reaches_game(x / 2, client.bottom / 2),
                      "screen-size window: a click on a black bar does nothing");
            }
            check(click_reaches_game(client.right / 2, client.bottom / 2),
                  "screen-size window: a click on the picture reaches the game");
        }
        if (convert != NULL) {
            mouse_checks("screen-size window", convert, rect, stretch);
        }
    }
    /* The GPU ran late: the rest of the session at 2x, the same filter otherwise. */
    step_down();
    compare("screen-2x", picture, &frame, argv[5], stretch, 1);
    /* The game's window size stays the game's: this companion has no window-size hook. */
    {
        RECT client;
        ((window_xy_fn)*game_import("SDL_SetWindowSize"))(window, GAME_W, GAME_H);
        drain();
        GetClientRect(g_hwnd, &client);
        check(client.right == GAME_W && client.bottom == GAME_H &&
                  *game_import("SDL_SetWindowSize") == (void *)GetProcAddress(g_sdl, "SDL_SetWindowSize"),
              "the game putting its window back to 1024x768 gets 1024x768, through SDL's own SDL_SetWindowSize");
    }
    {
        draws_fn draws = (draws_fn)GetProcAddress(fix, "B200SharpPicture_TestDraws");
        if (draws == NULL) {
            check(0, "the companion counts its drawn pictures");
        } else {
            run_frame(g_object);   /* the new device after the window's size changed: its picture comes next frame */
            drain();
            still_frames(picture, draws, &frame, stretch);
        }
    }
    ((quit_fn)GetProcAddress(g_sdl, "SDL_Quit"))();
    printf("== %d check(s), %d failure(s) ==\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}

int main(int argc, char **argv) {
    /* The screen's real pixels (system DPI aware), so a screen-size window can show the picture more than twice its
       size (the 4x path) on a laptop at 150%, as the game's window does on a 4K screen at 100%. */
    typedef BOOL(WINAPI * context_fn)(HANDLE);
    context_fn context = (context_fn)GetProcAddress(GetModuleHandleA("user32.dll"), "SetProcessDpiAwarenessContext");
    if (context == NULL || !context((HANDLE)(INT_PTR)-2)) {
        SetProcessDPIAware();
    }
    return run(argc, argv);
}
