// tests/test_b200_skin_rows_identical.py's harness. Compiled in one translation unit right after a b200skin.cpp
// (today's, or the one before the pre-warm, for "the same pixels as before"), so it calls that DLL's own functions
// natively: the game's sheets (only read) decoded here, the patcher's masks read by the DLL's own PictureReady.
//
//   harness <game folder\> <patcher folder\> tone [sheets]   every person of every row of each sheet in every tone,
//                                                             as B200Skin_TonePicture makes it: "row <sheet> <row>
//                                                             <left> <tone> <toned> <fnv of the pixels>"
//   harness <game folder\> <patcher folder\> time            ms: SameFile and LoadMaskPicture of a sheet, one head
//                                                             row, one body row
//   harness <game folder\> <patcher folder\> warm [sheets] [step]   (SKIN_WARM builds only) rows made by the pre-warm
//                                                             worker and taken by RowFor against MakeRow's on this
//                                                             thread, byte for byte: "warm <sheet> <row> <tone> <same>
//                                                             <taken>", then "warmdone <rows> <different> <taken>"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned long long HarnessFnv(const void *p, unsigned n) {
    unsigned long long h = 0xCBF29CE484222325ull;
    for (unsigned i = 0; i < n; ++i) { h ^= ((const unsigned char *)p)[i]; h *= 0x100000001B3ull; }
    return h;
}

// The game's sheet Images\<file> as 0xAARRGGBB pixels (an 8-bit RGBA picture, as every sheet of people is).
static unsigned *DecodeSheet(const wchar_t *file, int *wOut, int *hOut) {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, GameFolder, L"Images\\", file);
    unsigned size = 0;
    unsigned char *png = ReadWhole(path, &size, 64u << 20);
    if (!png) return 0;
    unsigned char *idat = (unsigned char *)malloc(size);
    unsigned w = 0, h = 0, n = 0, pos = 8;
    while (pos + 12 <= size) {
        const unsigned len = Big32(png + pos);
        const unsigned char *kind = png + pos + 4, *body = png + pos + 8;
        if (!memcmp(kind, "IHDR", 4)) {
            w = Big32(body);
            h = Big32(body + 4);
            if (body[8] != 8 || body[9] != 6 || body[12] != 0) { free(idat); return 0; }
        } else if (!memcmp(kind, "IDAT", 4)) {
            memcpy(idat + n, body, len);
            n += len;
        }
        pos += len + 12;
    }
    const unsigned line = w * 4 + 1;
    unsigned char *raw = (unsigned char *)malloc(line * h);
    unsigned made = 0;
    if (!Inflate(idat + 2, n - 6, raw, line * h, &made) || made != line * h) { free(idat); free(raw); return 0; }
    unsigned *out = (unsigned *)malloc(w * h * 4);
    for (unsigned y = 0; y < h; ++y) {
        unsigned char *row = raw + y * line + 1, *up = y ? raw + (y - 1) * line + 1 : 0;
        const unsigned f = row[-1];
        for (unsigned x = 0; x < w * 4; ++x) {
            const unsigned a = x >= 4 ? row[x - 4] : 0, b = up ? up[x] : 0, c = x >= 4 && up ? up[x - 4] : 0;
            unsigned v = row[x];
            if (f == 1) v += a;
            else if (f == 2) v += b;
            else if (f == 3) v += (a + b) / 2;
            else if (f == 4) {
                const int p = (int)a + (int)b - (int)c, pa = abs(p - (int)a), pb = abs(p - (int)b), pc = abs(p - (int)c);
                v += pa <= pb && pa <= pc ? a : pb <= pc ? b : c;
            }
            row[x] = (unsigned char)v;
        }
        for (unsigned x = 0; x < w; ++x) {
            const unsigned char *q = row + 4 * x;
            out[y * w + x] = (unsigned)q[3] << 24 | (unsigned)q[0] << 16 | (unsigned)q[1] << 8 | q[2];
        }
    }
    free(idat);
    free(raw);
    VirtualFree(png, 0, MEM_RELEASE);
    *wOut = (int)w;
    *hOut = (int)h;
    return out;
}

static bool Wanted(const char *list, int i) {
    if (!list || !*list || !strcmp(list, "all")) return true;
    char text[256];
    strncpy_s(text, list, _TRUNCATE);
    char *next = 0;
    for (char *t = strtok_s(text, ",", &next); t; t = strtok_s(0, ",", &next))
        if (atoi(t) == i) return true;
    return false;
}

static double Ms(LARGE_INTEGER a, LARGE_INTEGER b) {
    LARGE_INTEGER f;
    QueryPerformanceFrequency(&f);
    return (double)(b.QuadPart - a.QuadPart) * 1000.0 / (double)f.QuadPart;
}

static SdlFormat HarnessFormat = { 0, 0, 32, 4, { 0, 0 }, 0x00FF0000u, 0x0000FF00u, 0x000000FFu, 0xFF000000u };
static SdlSurface *__cdecl HarnessCreate(unsigned, int w, int h, int, unsigned, unsigned, unsigned, unsigned) {
    SdlSurface *s = (SdlSurface *)calloc(1, sizeof(SdlSurface));
    s->format = &HarnessFormat;
    s->w = w;
    s->h = h;
    s->pitch = w * 4;
    s->pixels = calloc((size_t)w * h, 4);
    return s;
}
static void __cdecl HarnessFree(SdlSurface *s) {
    if (!s) return;
    free(s->pixels);
    free(s);
}

static int TonePerson(const SkinSheetInfo &info, unsigned *pixels, int w, int left, int top, int width, int height,
                      int tone) {
    return B200Skin_TonePicture(info.file, left, top, width, height, pixels + (size_t)top * w + left, w * 4,
                                0x00FF0000u, 0x0000FF00u, 0x000000FFu, 0xFF000000u, tone);
}

static void ToneAll(const char *sheets) {
    for (int i = 0; i < SKIN_SHEET_COUNT; ++i) {
        if (!Wanted(sheets, i)) continue;
        const SkinSheetInfo &info = SkinSheetInfos[i];
        int w = 0, h = 0;
        unsigned *pixels = DecodeSheet(info.file, &w, &h);
        if (!pixels) { printf("nosheet %d\n", i); continue; }
        unsigned *work = (unsigned *)malloc((size_t)w * h * 4);
        const int rowHeight = h / info.rows, personWidth = PersonWidth(i, w);
        for (int r = 0; r < info.rows; ++r)
            for (int left = 0; left + personWidth <= w; left += personWidth)
                for (int tone = 1; tone <= (int)SKIN_TONE_COUNT; ++tone) {
                    for (int y = r * rowHeight; y < (r + 1) * rowHeight; ++y)
                        memcpy(work + (size_t)y * w + left, pixels + (size_t)y * w + left, (size_t)personWidth * 4);
                    const int toned = TonePerson(info, work, w, left, r * rowHeight, personWidth, rowHeight, tone);
                    unsigned long long fnv = 0xCBF29CE484222325ull;
                    for (int y = r * rowHeight; y < (r + 1) * rowHeight; ++y)
                        fnv ^= HarnessFnv(work + (size_t)y * w + left, (unsigned)personWidth * 4) + (unsigned)y;
                    printf("row %d %d %d %d %d %016llx\n", i, r, left, tone, toned, fnv);
                }
        free(work);
        free(pixels);
        fflush(stdout);
    }
}

static void Time() {
    LARGE_INTEGER a, b;
    for (int i = 0; i < SKIN_SHEET_COUNT; ++i) {
        const SkinSheetInfo &info = SkinSheetInfos[i];
        double same = 1e9, mask = 1e9;
        for (int k = 0; k < 3; ++k) {
            QueryPerformanceCounter(&a);
            SameFile(info.file, info.fileSize, info.fileHash);
            QueryPerformanceCounter(&b);
            if (Ms(a, b) < same) same = Ms(a, b);
            unsigned stride = 0;
            bool soft = false;
            QueryPerformanceCounter(&a);
            unsigned char *skin = LoadMaskPicture(info.file, info.width, info.height, &stride, &soft);
            QueryPerformanceCounter(&b);
            if (skin) VirtualFree(skin, 0, MEM_RELEASE);
            if (Ms(a, b) < mask) mask = Ms(a, b);
        }
        printf("sheet %d samefile %.2f loadmask %.2f\n", i, same, mask);
    }
    const int sheets[2] = { 5, 7 }, rows[2] = { 7, 12 };      // male_heads00 row 7, male_bodies00 row 12
    for (int s = 0; s < 2; ++s) {
        const SkinSheetInfo &info = SkinSheetInfos[sheets[s]];
        int w = 0, h = 0;
        unsigned *pixels = DecodeSheet(info.file, &w, &h);
        unsigned *work = (unsigned *)malloc((size_t)w * h * 4);
        const int rowHeight = h / info.rows;
        double best = 1e9;
        for (int k = 0; k < 3; ++k)
            for (int tone = 1; tone <= (int)SKIN_TONE_COUNT; tone += 7) {
                memcpy(work, pixels, (size_t)w * h * 4);
                QueryPerformanceCounter(&a);
                TonePerson(info, work, w, 0, rows[s] * rowHeight, PersonWidth(sheets[s], w), rowHeight, tone);
                QueryPerformanceCounter(&b);
                if (Ms(a, b) < best) best = Ms(a, b);
            }
        printf("row %s %.2f\n", s ? "body" : "head", best);
        free(work);
        free(pixels);
    }
}

#ifdef SKIN_WARM
static void ClearRows() {
    for (int k = 0; k < ROW_COUNT; ++k)
        if (Rows[k].surface) { FreeSurface(Rows[k].surface); Rows[k].surface = 0; }
    RowBytes = 0;
}
static int Busy() {
    int n = 0;
    for (int k = 0; k < WARM_MOST; ++k) n += WarmRows[k].state == WARM_WAITING || WarmRows[k].state == WARM_MAKING;
    return n;
}
static bool ReadyFor(int pic, int row, unsigned tone) {
    for (int k = 0; k < WARM_MOST; ++k)
        if (WarmRows[k].state == WARM_READY && WarmRows[k].pic == pic && WarmRows[k].row == row
            && WarmRows[k].tone == tone) return true;
    return false;
}
static SdlSurface *DrawRow(int i, SdlSurface *live, int cellHeight, int row, unsigned tone) {    // as SwapBlit does
    return RowFor(i, row, tone, 0, (unsigned)(row * cellHeight), live, row * cellHeight, cellHeight,
                  CellWidth(i, live->w), PersonWidth(i, live->w), SkinColumns[i].lips);
}

static void WarmRowOf(int i, SdlSurface *live, int cellHeight, int row, unsigned tone, unsigned *bytes) {   // as WarmQueue
    WarmAdd(i, row, tone, 0, (unsigned)(row * cellHeight), live, row * cellHeight, cellHeight, CellWidth(i, live->w),
            PersonWidth(i, live->w), SkinColumns[i].lips, -1, bytes);
}

static void Warm(const char *sheets, int step) {
    StartWarm();
    if (!WarmWake) { printf("noworker\n"); return; }
    unsigned rows = 0, different = 0, taken = 0;
    for (int i = 0; i < SKIN_SHEET_COUNT; ++i) {
        if (!Wanted(sheets, i)) continue;
        const SkinSheetInfo &info = SkinSheetInfos[i];
        int w = 0, h = 0;
        unsigned *pixels = DecodeSheet(info.file, &w, &h);
        if (!pixels) { printf("nosheet %d\n", i); continue; }
        SdlSurface live = { 0, &HarnessFormat, w, h, w * 4, pixels };
        const int cellHeight = h / info.rows;
        if (!PictureReady(i)) { printf("nomask %d\n", i); free(pixels); continue; }   // as SwapBlit, before RowFor
        static int all[2][64 * 16];
        int total = 0;
        for (int r = 0; r < info.rows; ++r)
            for (int tone = 1; tone <= (int)SKIN_TONE_COUNT; ++tone)
                if (!((r * (int)SKIN_TONE_COUNT + tone + i) % step)) { all[0][total] = r; all[1][total++] = tone; }
        for (int first = 0; first < total; first += 32) {
            int keys[2][32], count = 0;
            for (int k = first; k < total && count < 32; ++k) { keys[0][count] = all[0][k]; keys[1][count++] = all[1][k]; }
            unsigned bytes = 0;
            for (int k = 0; k < count; ++k) WarmRowOf(i, &live, cellHeight, keys[0][k], (unsigned)keys[1][k], &bytes);
            WarmCsr = _mm_getcsr();
            SetEvent(WarmWake);
            // every fourth row the game draws at once, while the worker may be on it: made here, never waited for
            for (int k = 3; k < count; k += 4) DrawRow(i, &live, cellHeight, keys[0][k], (unsigned)keys[1][k]);
            for (int waited = 0; Busy() && waited < 600000; ++waited) Sleep(1);
            for (int k = 0; k < count; ++k) {
                const int row = keys[0][k];
                const unsigned t = (unsigned)keys[1][k];
                const bool ready = ReadyFor(i, row, t);
                const unsigned madeBefore = B200Skin_Status.made;
                SdlSurface *drawn = DrawRow(i, &live, cellHeight, row, t);
                const bool took = ready && !ReadyFor(i, row, t) && B200Skin_Status.made == madeBefore + 1;
                SdlSurface *own = MakeRow(*Published(i), 0, (unsigned)(row * cellHeight), &live, row * cellHeight,
                                          cellHeight, CellWidth(i, w), PersonWidth(i, w), t, SkinColumns[i].lips);
                const bool same = (!drawn && !own) || (drawn && own && drawn->pitch == own->pitch
                    && !memcmp(drawn->pixels, own->pixels, (size_t)own->pitch * cellHeight));
                printf("warm %d %d %u %d %d\n", i, row, t, same ? 1 : 0, took ? 1 : 0);
                if (own) FreeSurface(own);
                ++rows;
                different += same ? 0 : 1;
                taken += took ? 1 : 0;
            }
            ClearRows();
        }
        free(pixels);
        fflush(stdout);
    }
    // a new load lets everything queued go, the row being made too, and nothing is left waiting
    int w = 0, h = 0;
    unsigned *pixels = DecodeSheet(SkinSheetInfos[2].file, &w, &h);
    SdlSurface live = { 0, &HarnessFormat, w, h, w * 4, pixels };
    PictureReady(2);
    unsigned bytes = 0;
    for (int r = 0; r < 20; ++r) WarmRowOf(2, &live, h / SkinSheetInfos[2].rows, r, 3, &bytes);
    SetEvent(WarmWake);
    Sleep(5);
    DropWarm();
    for (int waited = 0; waited < 60000; ++waited) {
        int left = 0;
        for (int k = 0; k < WARM_MOST; ++k) left += WarmRows[k].state != WARM_FREE;
        if (!left) break;
        Sleep(1);
    }
    int left = 0;
    for (int k = 0; k < WARM_MOST; ++k) left += WarmRows[k].state != WARM_FREE;
    printf("dropped %d\n", left);
    free(pixels);
    printf("warmdone %u %u %u\n", rows, different, taken);
}
#endif

int main(int argc, char **argv) {
    if (argc < 4) return 2;
    wchar_t *folders[2] = { GameFolder, Folder };
    for (int k = 0; k < 2; ++k) {          // each with its closing backslash
        MultiByteToWideChar(CP_ACP, 0, argv[1 + k], -1, folders[k], MAX_PATH - 1);
        const size_t n = wcslen(folders[k]);
        if (n && folders[k][n - 1] != L'\\') { folders[k][n] = L'\\'; folders[k][n + 1] = 0; }
    }
    CreateSurface = HarnessCreate;
    FreeSurface = HarnessFree;
    ((SkinStatus *)&B200Skin_Status)->installed = 1;
    if (!strcmp(argv[3], "tone")) ToneAll(argc > 4 ? argv[4] : 0);
    else if (!strcmp(argv[3], "time")) Time();
#ifdef SKIN_WARM
    else if (!strcmp(argv[3], "warm")) Warm(argc > 4 ? argv[4] : 0, argc > 5 ? atoi(argv[5]) : 1);
#endif
    else return 2;
    return 0;
}
