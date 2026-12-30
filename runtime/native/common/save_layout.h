/* save_layout.h -- one folder per save (the owner, #38): the native twin of src/vf2_save_layout.py's route(), the one
   answer every DLL asks before it reads or writes a save's data file, so a DLL and the patcher always pick the same
   file (docs/per-save-folders.md sections 4 and 5).

       the older layout   <save folder>\Virtual Families 2 Patcher Data\<Kind>\<save file><ext>
       the save's own     <save folder>\Virtual Families 2 Patcher\Save <S>\Data\<Kind>\<save file><ext>
       the short layout   <save folder>\Patcher\Save <S>\<Kind><ext>   ("<Kind> <n><ext>" for the older copy, n = S + 20)

   SHORT NAMES (a deep save folder's files ran past Windows' path limit). The short layout is
   in use in a save folder once its "Patcher" folder is there. Only the patcher makes that folder, after it has seen
   that every installed copy's DLLs know the short names (vf2_layout_marker), so an older DLL that shares the save folder
   never loses a file to it. While it is not there, one file-system question more is asked and every answer is what it
   was. Once it is there (vf2_layout_shorten):

     A. a link on the way to the short place ("Save <S>", "Logs" or the file itself): the longer places' answer, and a
        writer logs it. "Patcher" itself a link: the short layout is not in use;
     B. only a longer place has the file: that place, for reading and writing (the patcher's move brings it over; a
        DLL never leaves two copies of a file, of which the stale one could come back);
     C. both a longer place and the short one: the one written last (a tie: the short one);
     D. only the short place has it, or none: the short place.

   The files that have one long place only (the logs, the statistics, the looks, Last Names, the written events) go
   through vf2_layout_file, with the same rules A to D and the names of vf2_layout_names.

   In the two longer layouts a file keeps its name ("Virtual Families 2<n>.ldw.dat", n = S or S + 20; the Names file's ".ldw.txt"), and a
   helper file (".tmp", ".new", ".revive-tmp", ".unreadable-<k>.dat") goes where its file goes.

   vf2_layout_route(older) gives the one place to read AND write, decided only by what is already there:
     1. a save's own place that does not fit MAX_PATH (its file's length plus the helper names' room, as the patcher
        counts it), or that a link (a junction or a symbolic link) is on the way to -- Virtual Families 2 Patcher,
        Save <S>, Data, <Kind> or the file itself -- is never used: the older place. A writer then logs
        vf2_layout_link_note (src/vf2_save_layout.py LINK_WRITTEN: "A link (a junction or a symbolic link) was found
        at ..., so ... was written in the older place, ..., instead."). A link on the way to a place too long to use
        is still named, as the Python writer's log_written looks at links only, whatever the length. A helper file's
        own place there that is a link counts too, for that helper (vf2_save_layout._link_at): its older place, even
        when its file is ordinary and stays in the save's own place; a writer asks vf2_layout_temp for its temporary
        file and logs it;
     2. only one place has the file: that one;
     3. both have it: the one written last; a tie: the save's own;
     4. neither has it: the save's own place once its Save <S>\Data\<Kind> folder exists, else the older place.
   A file that does not move (not a save's file of a kind below) is used where it is.

   NOTHING IS MOVED, MADE OR WRITTEN HERE (but the older layout's two folders, made by vf2_layout_temp for a writer's
   temporary file kept out of a link): only the player's "Move Files to Save Folders..." moves files. With no
   save's own folder of a kind, every answer is the older path, exactly as each DLL built it before.

   The paths are ANSI, as the game's MakeGameStatePath builds them: their length in bytes is what the patcher's
   _fits counts (the longer of a path's UTF-16 units and its ANSI bytes; an ANSI path's units are never more than
   its bytes). What is there is asked with FindFirstFile on the exact path (never a pattern): its attributes, the
   time it was written and, for a reparse point, its tag (a link when the tag is a name surrogate, as
   vf2_long_paths.is_link says). Every question, removal and folder here goes through long_path.h: a path past
   MAX_PATH (a deep save folder) by its wide "\\?\" form, a shorter one by the ANSI call as before. */
#pragma once

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include "long_path.h"   /* every file call on a save's path, past MAX_PATH too */

#define VF2_LAYOUT_DATA "Virtual Families 2 Patcher Data"     /* the older layout: one folder for every save */
#define VF2_LAYOUT_SAVES "Virtual Families 2 Patcher"         /* the save's own folder: SAVES\Save <S> */
#define VF2_LAYOUT_SAVE_DATA "Data"
#define VF2_LAYOUT_SHORT "Patcher"     /* the short layout: SHORT\Save <S>; there: in use */
#define VF2_LAYOUT_MAX_PATH 260        /* the games' path limit: a save's own place that would not fit is never used */
/* the longest helper name a writer adds (".unreadable-<k>.dat", ".revive-tmp") */
#define VF2_LAYOUT_HELPER_ROOM 32
/* every path buffer here: a save's path (under MAX_PATH) with the deepest place the router builds from it (its own
   place, "Virtual Families 2 Patcher\Save <S>\Data\<Kind>\", is 48 to 60 characters longer than the save's name) */
#define VF2_LAYOUT_CAP (VF2_LAYOUT_MAX_PATH + 128)

/* The kinds that move, as src/vf2_save_layout.py KINDS names them (tests/test_save_layout_native.py compares the
   two), with the extension of their files: X(the caller's name, the kind folder, the extension). */
#define VF2_LAYOUT_KINDS(X) \
    X(VF2_KIND_CHILDREN, "Children", ".dat")                 /* b200kids SidecarPath */ \
    X(VF2_KIND_OUTFITS, "Outfits", ".dat")                   /* b200outfits SidecarPath */ \
    X(VF2_KIND_SKIN_TONES, "Skin Tones", ".dat")             /* b200skin SidecarPath */ \
    X(VF2_KIND_ITEM_SLOTS, "Item Slots", ".dat")             /* b200slots SidecarPath */ \
    X(VF2_KIND_FURNITURE_LAYERS, "Furniture Layers", ".dat") /* b200layers SidecarPath */ \
    X(VF2_KIND_DOUBLERS, "Doublers", ".dat")                 /* b200upgrades, the Money and Food Doublers */ \
    X(VF2_KIND_REVIVE, "Revive", ".dat")                     /* b200revive Paths */ \
    X(VF2_KIND_TIME_SKIP, "Time Skip", ".dat")               /* b200time_time.inc SkipFilePath */ \
    X(VF2_KIND_NAMES, "Names", ".txt")                       /* b200names.inc and b200history.cpp NamesPath */

enum {
#define VF2_LAYOUT_ENUM(id, name, ext) id,
    VF2_LAYOUT_KINDS(VF2_LAYOUT_ENUM)
#undef VF2_LAYOUT_ENUM
    VF2_KIND_COUNT
};

/* What is at a path (vf2_layout_stat). UNKNOWN: there, but not examinable (counted as there, as the patcher does). */
enum { VF2_LAYOUT_ABSENT, VF2_LAYOUT_FILE, VF2_LAYOUT_FOLDER, VF2_LAYOUT_UNKNOWN };

/* What vf2_layout_route answered. */
enum { VF2_LAYOUT_FAILED, VF2_LAYOUT_OLDER, VF2_LAYOUT_OWN, VF2_LAYOUT_IS_SHORT };

static const char vf2_layout_marker[] = "Virtual Families 2 per-save routing, version 2";
/* Read by every answer, so the marker is in every DLL that asks for one (a linker drops what nothing uses): how the
   patcher tells that a DLL knows the short names. */
static const char *volatile vf2_layout_keep = vf2_layout_marker;

static __inline const char *vf2_layout_kind_name(int kind) {
    switch (kind) {
#define VF2_LAYOUT_NAME(id, name, ext) case id: return name;
    VF2_LAYOUT_KINDS(VF2_LAYOUT_NAME)
#undef VF2_LAYOUT_NAME
    }
    return 0;
}

static __inline const char *vf2_layout_kind_ext(int kind) {
    switch (kind) {
#define VF2_LAYOUT_EXT(id, name, ext) case id: return ext;
    VF2_LAYOUT_KINDS(VF2_LAYOUT_EXT)
#undef VF2_LAYOUT_EXT
    }
    return 0;
}

static __inline unsigned vf2_layout_len(const char *s) {
    unsigned n = 0;
    while (s[n]) ++n;
    return n;
}

static __inline char vf2_layout_lower(char c) { return c >= 'A' && c <= 'Z' ? (char)(c + ('a' - 'A')) : c; }

static __inline int vf2_layout_sep(char c) { return c == '\\' || c == '/'; }

/* Whether the `n` characters at `a` are `b` (all of it), whatever their case. */
static __inline int vf2_layout_is(const char *a, unsigned n, const char *b) {
    unsigned i;
    for (i = 0; i < n; ++i)
        if (!b[i] || vf2_layout_lower(a[i]) != vf2_layout_lower(b[i])) return 0;
    return b[n] == 0;
}

/* Appends `n` characters of `s` at out[*at]; 0 when they and the nul do not fit `cap`. */
static __inline int vf2_layout_put(char *out, unsigned *at, unsigned cap, const char *s, unsigned n) {
    unsigned i;
    if (*at + n + 1 > cap) return 0;
    for (i = 0; i < n; ++i) out[(*at)++] = s[i];
    out[*at] = 0;
    return 1;
}

/* The kind's folder in a save's own folder, from that folder: "\Data\<Kind>" (as vf2_layout_own builds it under
   SAVES\Save <S>). 0 when `kind` is no kind or it does not fit `cap`. Read-only: b200history's wipe compares with it. */
static __inline int vf2_layout_kind_folder(int kind, char *out, unsigned cap) {
    const char *name = vf2_layout_kind_name(kind);
    unsigned at = 0;
    if (cap) out[0] = 0;
    return name && vf2_layout_put(out, &at, cap, "\\", 1) &&
           vf2_layout_put(out, &at, cap, VF2_LAYOUT_SAVE_DATA, vf2_layout_len(VF2_LAYOUT_SAVE_DATA)) &&
           vf2_layout_put(out, &at, cap, "\\", 1) && vf2_layout_put(out, &at, cap, name, vf2_layout_len(name));
}

/* The slot of save file number `number` (S or S + 20), 0 none (vf2_save_layout._slot). */
static __inline int vf2_layout_slot(unsigned number) {
    if (number >= 1 && number <= 5) return (int)number;
    if (number >= 21 && number <= 25) return (int)number - 20;
    return 0;
}

/* Whether the `n` characters at `a` begin with all of `b`, whatever their case. */
static __inline int vf2_layout_starts(const char *a, unsigned n, const char *b) {
    unsigned i;
    for (i = 0; b[i]; ++i)
        if (i >= n || vf2_layout_lower(a[i]) != vf2_layout_lower(b[i])) return 0;
    return 1;
}

/* vf2_save_layout._unit_name: when the `n` characters at `name` are one save's file of a kind with extension `ext`
   ("Virtual Families 2<number>.ldw" and then `ext`, or `ext` and "." and more, or for ".dat" ".unreadable-<k>.dat"),
   the name of the file it belongs to (itself, or the file a helper file is beside) goes to unit (cap
   VF2_LAYOUT_CAP) and its slot to *slot; else 0. */
static __inline unsigned vf2_layout_unit(const char *name, unsigned n, const char *ext, char *unit, int *slot) {
    static const char aside[] = ".unreadable-";
    unsigned i = 18, e = vf2_layout_len(ext), number = 0, stem, at = 0;
    if (!vf2_layout_starts(name, n, "Virtual Families 2")) return 0;
    if (i >= n || name[i] < '0' || name[i] > '9') return 0;
    for (; i < n && name[i] >= '0' && name[i] <= '9'; ++i)
        if (number < 1000) number = number * 10 + (unsigned)(name[i] - '0');
    if (!vf2_layout_starts(name + i, n - i, ".ldw")) return 0;
    stem = i + 4;
    *slot = vf2_layout_slot(number);
    if (!*slot) return 0;
    if (vf2_layout_starts(name + stem, n - stem, ext) && (n - stem == e || name[stem + e] == '.'))
        return vf2_layout_put(unit, &at, VF2_LAYOUT_CAP, name, stem + e) ? at : 0;
    if (vf2_layout_is(ext, e, ".dat") && vf2_layout_starts(name + stem, n - stem, aside)) {
        unsigned j = stem + sizeof(aside) - 1, digits = 0;
        for (; j < n && name[j] >= '0' && name[j] <= '9'; ++j) ++digits;
        if (digits && n - j == 4 && vf2_layout_is(name + j, 4, ".dat"))
            return vf2_layout_put(unit, &at, VF2_LAYOUT_CAP, name, stem) &&
                   vf2_layout_put(unit, &at, VF2_LAYOUT_CAP, ".dat", 4) ? at : 0;
    }
    return 0;
}

/* What is at `path` (FindFirstFile on the exact path, vf2_long_find: past MAX_PATH too); `written` (optional) gets
   its last write time, `link` (optional) whether it is a link (a reparse point whose tag is a name surrogate: a
   junction or a symbolic link). */
static __inline int vf2_layout_stat(const char *path, ULONGLONG *written, int *link) {
    DWORD attributes = 0, tag = 0;
    FILETIME time;
    if (written) *written = 0;
    if (link) *link = 0;
    if (!vf2_long_find(path, &attributes, &time, &tag)) {
        DWORD e = GetLastError();
        /* certainly not there: what Python's os.stat raises FileNotFoundError or NotADirectoryError for */
        return e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND || e == ERROR_INVALID_DRIVE ||
               e == ERROR_NO_MORE_FILES || e == ERROR_BAD_NETPATH || e == ERROR_BAD_NET_NAME ||
               e == ERROR_BAD_PATHNAME || e == ERROR_FILENAME_EXCED_RANGE || e == ERROR_DIRECTORY
            ? VF2_LAYOUT_ABSENT : VF2_LAYOUT_UNKNOWN;
    }
    if (written) *written = ((ULONGLONG)time.dwHighDateTime << 32) | time.dwLowDateTime;
    if (link) *link = (attributes & FILE_ATTRIBUTE_REPARSE_POINT) && (tag & 0x20000000u) ? 1 : 0;
    return (attributes & FILE_ATTRIBUTE_DIRECTORY) ? VF2_LAYOUT_FOLDER : VF2_LAYOUT_FILE;
}

/* The parts of an older-layout path: the folder that holds VF2_LAYOUT_DATA (`base` characters, its separator
   included), the kind, and the name (vf2_save_layout.per_save_place: names only, nothing is looked at). 0 when
   `older` is not a save's file of a kind that moves. */
static __inline int vf2_layout_parts(const char *older, unsigned *base, int *kind, unsigned *name, char *unit,
                                     int *slot) {
    unsigned n = vf2_layout_len(older), cut[3], k = 0, i = n, kindAt, kindLen;
    int which;
    while (i > 0 && k < 3) {
        --i;
        if (vf2_layout_sep(older[i])) cut[k++] = i;
    }
    if (k < 3) return 0;                                          /* a folder before the data folder is needed */
    if (!vf2_layout_is(older + cut[2] + 1, cut[1] - cut[2] - 1, VF2_LAYOUT_DATA)) return 0;
    kindAt = cut[1] + 1;
    kindLen = cut[0] - kindAt;
    *kind = -1;
    for (which = 0; which < VF2_KIND_COUNT; ++which)
        if (vf2_layout_is(older + kindAt, kindLen, vf2_layout_kind_name(which))) *kind = which;
    if (*kind < 0) return 0;
    *base = cut[2] + 1;
    *name = cut[0] + 1;
    return vf2_layout_unit(older + *name, n - *name, vf2_layout_kind_ext(*kind), unit, slot) != 0;
}

/* <base>Virtual Families 2 Patcher\Save <slot>\Data\<Kind>[\<name>] into out (cap); `upTo` 0..4 stops after that
   many folders (1: Virtual Families 2 Patcher ... 4: <Kind>). 0 when it does not fit. */
static __inline int vf2_layout_own(const char *older, unsigned base, int kind, int slot, const char *name,
                                   unsigned upTo, char *out, unsigned cap) {
    static const char save[] = "\\Save ";
    char digit = (char)('0' + slot);
    const char *kindName = vf2_layout_kind_name(kind);
    unsigned at = 0;
    if (!vf2_layout_put(out, &at, cap, older, base)) return 0;
    if (!vf2_layout_put(out, &at, cap, VF2_LAYOUT_SAVES, sizeof(VF2_LAYOUT_SAVES) - 1)) return 0;
    if (upTo == 1) return 1;
    if (!vf2_layout_put(out, &at, cap, save, sizeof(save) - 1) || !vf2_layout_put(out, &at, cap, &digit, 1)) return 0;
    if (upTo == 2) return 1;
    if (!vf2_layout_put(out, &at, cap, "\\", 1) ||
        !vf2_layout_put(out, &at, cap, VF2_LAYOUT_SAVE_DATA, sizeof(VF2_LAYOUT_SAVE_DATA) - 1)) return 0;
    if (upTo == 3) return 1;
    if (!vf2_layout_put(out, &at, cap, "\\", 1) || !vf2_layout_put(out, &at, cap, kindName, vf2_layout_len(kindName)))
        return 0;
    if (upTo == 4) return 1;
    return vf2_layout_put(out, &at, cap, "\\", 1) && vf2_layout_put(out, &at, cap, name, vf2_layout_len(name));
}

/* The two longer layouts' answer (rules 1 to 4 at the top) for the file at `older` (a path of the older layout), into
   out (cap, the nul included): VF2_LAYOUT_OLDER or VF2_LAYOUT_OWN, VF2_LAYOUT_FAILED when it does not fit. `link`
   (optional, linkCap) gets the first link on the way to the save's own place when that is why the older place was
   chosen, else "". */
static __inline int vf2_layout_long(const char *older, char *out, unsigned cap, char *link, unsigned linkCap) {
    char unit[VF2_LAYOUT_CAP], own[VF2_LAYOUT_CAP], step[VF2_LAYOUT_CAP], olderUnit[VF2_LAYOUT_CAP];
    unsigned base = 0, name = 0, n = vf2_layout_len(older), at = 0, depth;
    int kind = -1, slot = 0, olderThere, ownThere, isLink, fits;
    ULONGLONG olderWritten = 0, ownWritten = 0;
    if (link && linkCap) link[0] = 0;
    if (n + 1 > cap) return VF2_LAYOUT_FAILED;
    for (at = 0; at <= n; ++at) out[at] = older[at];
    if (!vf2_layout_parts(older, &base, &kind, &name, unit, &slot)) return VF2_LAYOUT_OLDER;
    /* the file's own place in the save's folder, the length the rule checks (a helper file: its file's) */
    if (!vf2_layout_own(older, base, kind, slot, unit, 5, own, sizeof(own))) return VF2_LAYOUT_OLDER;
    fits = vf2_layout_len(own) + VF2_LAYOUT_HELPER_ROOM < VF2_LAYOUT_MAX_PATH;
    /* a link on the way, the file included: the save's own place is outside the save folder (looked at even when it
       does not fit: the link is named, and a writer logs it, as log_written does whatever the length) */
    for (depth = 1; depth <= 5; ++depth) {
        const char *probe = own;
        if (depth < 5) {
            if (!vf2_layout_own(older, base, kind, slot, unit, depth, step, sizeof(step))) return VF2_LAYOUT_OLDER;
            probe = step;
        }
        if (vf2_layout_stat(probe, 0, &isLink) == VF2_LAYOUT_ABSENT) break;     /* nothing deeper is there */
        if (isLink) {
            if (link && linkCap) {
                at = 0;
                vf2_layout_put(link, &at, linkCap, probe, vf2_layout_len(probe));
            }
            return VF2_LAYOUT_OLDER;
        }
    }
    /* a helper file's own place that is itself a link (vf2_save_layout._link_at): it would be written through even
       when its file is ordinary, so it is never used either */
    if (!vf2_layout_is(older + name, n - name, unit) &&
        vf2_layout_own(older, base, kind, slot, older + name, 5, step, sizeof(step)) &&
        vf2_layout_stat(step, 0, &isLink) != VF2_LAYOUT_ABSENT && isLink) {
        if (link && linkCap) {
            at = 0;
            vf2_layout_put(link, &at, linkCap, step, vf2_layout_len(step));
        }
        return VF2_LAYOUT_OLDER;
    }
    if (!fits) return VF2_LAYOUT_OLDER;                   /* too long: never used */
    at = 0;
    if (!vf2_layout_put(olderUnit, &at, sizeof(olderUnit), older, name) ||
        !vf2_layout_put(olderUnit, &at, sizeof(olderUnit), unit, vf2_layout_len(unit)))
        return VF2_LAYOUT_OLDER;
    olderThere = vf2_layout_stat(olderUnit, &olderWritten, 0);
    ownThere = vf2_layout_stat(own, &ownWritten, 0);
    if (olderThere == VF2_LAYOUT_ABSENT && ownThere == VF2_LAYOUT_ABSENT) {
        if (!vf2_layout_own(older, base, kind, slot, unit, 4, step, sizeof(step)) ||
            vf2_layout_stat(step, 0, 0) != VF2_LAYOUT_FOLDER)
            return VF2_LAYOUT_OLDER;
    } else if (ownThere == VF2_LAYOUT_ABSENT) {
        return VF2_LAYOUT_OLDER;
    } else if (olderThere == VF2_LAYOUT_FILE && ownThere == VF2_LAYOUT_FILE && olderWritten > ownWritten) {
        return VF2_LAYOUT_OLDER;
    }
    /* the save's own place, under the name asked for (a helper file beside its file) */
    if (!vf2_layout_own(older, base, kind, slot, older + name, 5, step, sizeof(step))) return VF2_LAYOUT_OLDER;
    n = vf2_layout_len(step);
    if (n + 1 > cap) return VF2_LAYOUT_OLDER;
    for (at = 0; at <= n; ++at) out[at] = step[at];
    return VF2_LAYOUT_OWN;
}

/* The short layout's say (rules A to D at the top). `path`'s first `base` characters are the save folder (its last
   "\" included); `unit` is the file below "Patcher" ("Save 3\Children 23.dat") and `rel` the name asked for (the file
   itself, or a helper file beside it); `longUnit` the longer places' answer for the file. 1, the short place in `out`
   (cap) and "" in `link`: that is the place; 0: the longer places' answer stands, `out` untouched, `link` (optional)
   the link that is why, when one is. */
static __inline int vf2_layout_shorten(const char *path, unsigned base, const char *unit, const char *rel,
                                       const char *longUnit, char *out, unsigned cap, char *link, unsigned linkCap) {
    char at[VF2_LAYOUT_CAP + VF2_LAYOUT_HELPER_ROOM];
    unsigned n = 0, first, end, k = 0;
    int there = VF2_LAYOUT_ABSENT, old, isLink = 0;
    ULONGLONG shortWritten = 0, longWritten = 0;
    if (!vf2_layout_keep || !vf2_layout_put(at, &n, sizeof(at), path, base) ||
        !vf2_layout_put(at, &n, sizeof(at), VF2_LAYOUT_SHORT, sizeof(VF2_LAYOUT_SHORT) - 1))
        return 0;
    first = n;
    if (!vf2_layout_put(at, &n, sizeof(at), "\\", 1) || !vf2_layout_put(at, &n, sizeof(at), unit, vf2_layout_len(unit)))
        return 0;
    /* every part from "Patcher" down to the file: a link on the way, the longer places' answer (A) */
    for (end = first; end <= n; ++end) {
        char kept = at[end];
        if (end < n && kept != '\\') continue;
        at[end] = 0;
        there = vf2_layout_stat(at, end == n ? &shortWritten : 0, &isLink);
        if (there != VF2_LAYOUT_ABSENT && isLink) {
            /* "Patcher" itself a link: not in use, nothing to say */
            if (end != first && link && linkCap) vf2_layout_put(link, &k, linkCap, at, end);
            return 0;
        }
        at[end] = kept;
        if (end == first && (there == VF2_LAYOUT_ABSENT || there == VF2_LAYOUT_FILE)) return 0;   /* not in use */
        if (there == VF2_LAYOUT_ABSENT) break;               /* nothing further down is there either */
    }
    old = vf2_layout_stat(longUnit, &longWritten, 0);
    if (there == VF2_LAYOUT_ABSENT) {
        if (old != VF2_LAYOUT_ABSENT) return 0;                                                  /* B */
    } else if (old == VF2_LAYOUT_FILE && there == VF2_LAYOUT_FILE && longWritten > shortWritten) {
        return 0;                                            /* C: a longer place, written last */
    }
    n = first;                                               /* C and D, under the name asked for */
    at[n] = 0;
    if (!vf2_layout_put(at, &n, sizeof(at), "\\", 1) || !vf2_layout_put(at, &n, sizeof(at), rel, vf2_layout_len(rel)) ||
        n + 1 > cap)
        return 0;
    if (!vf2_layout_is(rel, vf2_layout_len(rel), unit) &&
        vf2_layout_stat(at, 0, &isLink) != VF2_LAYOUT_ABSENT && isLink) {
        if (link && linkCap) vf2_layout_put(link, &k, linkCap, at, n);     /* a helper that is itself a link (A) */
        return 0;
    }
    k = 0;
    vf2_layout_put(out, &k, cap, at, n);
    if (link && linkCap) link[0] = 0;
    return 1;
}

/* A kind's file (or a helper file beside it) in the short layout, below "Patcher": "Save <S>\<Kind>[ <n>]<the rest>",
   `name` being its longer name ("Virtual Families 2<n>.ldw<the rest>"). 0 when it does not fit. */
static __inline int vf2_layout_short_name(int kind, int slot, const char *name, char *out, unsigned cap) {
    const char *kindName = vf2_layout_kind_name(kind);
    unsigned at = 0, i = 18, digits = 18;
    char digit = (char)('0' + slot);
    while (name[digits] >= '0' && name[digits] <= '9') ++digits;
    while (i + 1 < digits && name[i] == '0') ++i;
    if (!vf2_layout_put(out, &at, cap, "Save ", 5) || !vf2_layout_put(out, &at, cap, &digit, 1) ||
        !vf2_layout_put(out, &at, cap, "\\", 1) || !vf2_layout_put(out, &at, cap, kindName, vf2_layout_len(kindName)))
        return 0;
    if (digits - i > 1 && (!vf2_layout_put(out, &at, cap, " ", 1) || !vf2_layout_put(out, &at, cap, name + i, digits - i)))
        return 0;                                            /* the older copy's number */
    return vf2_layout_put(out, &at, cap, name + digits + 4, vf2_layout_len(name + digits + 4));
}

/* The one place to read AND write the file at `older` (a path of the older layout), into out (cap, the nul
   included), by all the rules at the top: VF2_LAYOUT_OLDER, VF2_LAYOUT_OWN or VF2_LAYOUT_IS_SHORT, VF2_LAYOUT_FAILED
   when it does not fit. `link` (optional, linkCap) gets the first link on the way to a place that is why a longer one
   was chosen, else "". */
static __inline int vf2_layout_route(const char *older, char *out, unsigned cap, char *link, unsigned linkCap) {
    char unit[VF2_LAYOUT_CAP], shortUnit[VF2_LAYOUT_CAP], rel[VF2_LAYOUT_CAP], olderUnit[VF2_LAYOUT_CAP];
    char longUnit[VF2_LAYOUT_CAP];
    unsigned base = 0, name = 0, at = 0;
    int kind = -1, slot = 0, where = vf2_layout_long(older, out, cap, link, linkCap);
    if (where == VF2_LAYOUT_FAILED || !vf2_layout_parts(older, &base, &kind, &name, unit, &slot)) return where;
    if (!vf2_layout_short_name(kind, slot, unit, shortUnit, sizeof(shortUnit)) ||
        !vf2_layout_short_name(kind, slot, older + name, rel, sizeof(rel)) ||
        !vf2_layout_put(olderUnit, &at, sizeof(olderUnit), older, name) ||
        !vf2_layout_put(olderUnit, &at, sizeof(olderUnit), unit, vf2_layout_len(unit)) ||
        vf2_layout_long(olderUnit, longUnit, sizeof(longUnit), 0, 0) == VF2_LAYOUT_FAILED)
        return where;
    return vf2_layout_shorten(older, base, shortUnit, rel, longUnit, out, cap, link, linkCap) ? VF2_LAYOUT_IS_SHORT : where;
}

/* The long names below "Virtual Families 2 Patcher\Save <S>" the DLLs use and their short ones below "Patcher\Save <S>"
   ('#' is the save's number), and what follows both: '.' an extension, '0' a number and an extension. The first rows of
   vf2_save_layout.SLOT_NAMES, in the same order (tests/test_save_layout_native.py compares them). */
static const struct { const char *from, *to; char next; } vf2_layout_names[] = {
    { "Logs\\Family History\\Family History ", "Logs\\History ", '0' },
    { "Daily Changes\\Daily Changes", "Daily Changes", '.' },
    { "Statistics\\Family Statistics", "Statistics", '.' },
    { "Data\\Original Looks\\Original Looks - Save #", "Original Looks", '.' },
    { "Data\\Gender Presentation\\Gender Presentation - Save #", "Gender", '.' },
    { "Data\\Head Look\\Head Look - Save #", "Head Look", '.' },
    { "Data\\Custom Likes\\Custom Likes - Save #", "Custom Likes", '.' },
    { "Data\\Sex Changes\\Sex Changes - Save #", "Sex Changes", '.' },
    { "Data\\Number Names\\Virtual Families 2 Number Names - Save #", "Number Names", '.' },
    { "Data\\Last Names\\Virtual Families 2 Last Names - Save #", "Last Names", '.' },
};

/* Whether `text` is `from` ('#': the digit `slot`; any case) and a name that `next` allows; `*rest` is that name. */
static __inline int vf2_layout_named(const char *text, const char *from, char slot, char next, const char **rest) {
    unsigned i, d = 0;
    for (i = 0; from[i]; ++i)
        if (vf2_layout_lower(text[i]) != (from[i] == '#' ? slot : vf2_layout_lower(from[i]))) return 0;
    *rest = text + i;
    while (next == '0' && text[i + d] >= '0' && text[i + d] <= '9') ++d;
    if ((next == '0' && !d) || text[i + d] != '.') return 0;
    for (i += d; text[i]; ++i)
        if (vf2_layout_sep(text[i])) return 0;
    return 1;
}

/* `path` (cap, the nul included), a file's one long place, becomes the place it is read and written at now: rules A to
   D at the top. The long places:
       <save folder>\Virtual Families 2 Patcher\Save <S>\<a name of vf2_layout_names, or any other: kept as it is>
       <save folder>\Virtual Families 2 Patcher Data\Custom Events\Written Events.dat ("Patcher\Events\Written.dat")
       <save folder>\Virtual Families 2 Patcher Data\Custom Events\mail.dat ("Patcher\Events\mail.dat")
   Any other path stays as it is. Never longer than it was (a short name always is the shorter). */
static __inline void vf2_layout_file(char *path, unsigned cap) {
    char rel[VF2_LAYOUT_CAP], unit[VF2_LAYOUT_CAP], out[VF2_LAYOUT_CAP], longUnit[VF2_LAYOUT_CAP];
    static const char saves[] = VF2_LAYOUT_SAVES, data[] = VF2_LAYOUT_DATA;
    const char *rest = 0, *in;
    unsigned n = vf2_layout_len(path), i, k, m = 0, cut = 0, at = 0;
    int own = 0;
    if (n + 1 > cap || n + 1 > VF2_LAYOUT_CAP) return;
    /* the last "\<one of the two folders>\" of the path: `cut` begins it, `at` what is below it */
    for (i = 1; i < n; ++i) {
        if (!vf2_layout_sep(path[i - 1])) continue;
        for (k = i; path[k] && !vf2_layout_sep(path[k]); ++k) {}
        if (!path[k]) break;
        if (vf2_layout_is(path + i, k - i, saves)) { cut = i; at = k + 1; own = 1; }
        else if (vf2_layout_is(path + i, k - i, data)) { cut = i; at = k + 1; own = 0; }
    }
    if (!cut) return;
    in = path + at;
    if (own) {
        if (!vf2_layout_starts(in, n - at, "Save ") || in[5] < '1' || in[5] > '5' || !vf2_layout_sep(in[6]) ||
            !vf2_layout_put(rel, &m, sizeof(rel), "Save ", 5) || !vf2_layout_put(rel, &m, sizeof(rel), in + 5, 1) ||
            !vf2_layout_put(rel, &m, sizeof(rel), "\\", 1))
            return;
        rest = in + 7;
        for (i = 0; i < sizeof(vf2_layout_names) / sizeof(vf2_layout_names[0]); ++i)
            if (vf2_layout_named(in + 7, vf2_layout_names[i].from, in[5], vf2_layout_names[i].next, &rest)) {
                if (!vf2_layout_put(rel, &m, sizeof(rel), vf2_layout_names[i].to, vf2_layout_len(vf2_layout_names[i].to)))
                    return;
                break;
            } else {
                rest = in + 7;
            }
    } else if (vf2_layout_named(in, "Custom Events\\Written Events", 0, '.', &rest)) {
        if (!vf2_layout_put(rel, &m, sizeof(rel), "Events\\Written", 14)) return;
    } else if (vf2_layout_named(in, "Custom Events\\mail", 0, '.', &rest)) {
        if (!vf2_layout_put(rel, &m, sizeof(rel), "Events\\mail", 11)) return;
    } else {
        return;
    }
    if (!vf2_layout_put(rel, &m, sizeof(rel), rest, vf2_layout_len(rest))) return;
    for (i = 0; i <= m; ++i) unit[i] = rel[i];
    for (i = 0; i <= n; ++i) longUnit[i] = path[i];
    if (m > 4 && vf2_layout_is(rel + m - 4, 4, ".tmp"))      /* a temporary file goes beside its file */
        unit[m - 4] = longUnit[n - 4] = 0;
    if (!vf2_layout_shorten(path, cut, unit, rel, longUnit, out, sizeof(out), 0, 0)) return;
    k = vf2_layout_len(out);
    if (k + 1 > cap) return;
    for (i = 0; i <= k; ++i) path[i] = out[i];
}

/* The ANSI spelling of the wide `path` that the router counts: its own, or, where the save folder's name has letters the
   ANSI code page lacks, the same place with that folder's short (8.3) name, which is what the game itself is given
   then (native save_folder.h). 0 when it has neither, or does not fit. */
static __inline int vf2_layout_ansi(const wchar_t *path, char *ansi, unsigned cap) {
    static const char *const tops[2] = { VF2_LAYOUT_SAVES, VF2_LAYOUT_DATA };
    wchar_t root[VF2_LAYOUT_CAP], spelled[VF2_LAYOUT_CAP];
    BOOL lost = FALSE;
    DWORD got;
    unsigned i, k, t, cut = 0;
    int n = WideCharToMultiByte(CP_ACP, WC_NO_BEST_FIT_CHARS, path, -1, ansi, (int)cap, 0, &lost);
    if (n > 0 && !lost) return 1;
    for (i = 1; path[i - 1] && path[i]; ++i) {                /* the last "\<one of the patcher's two folders>\" */
        if (path[i - 1] != L'\\' && path[i - 1] != L'/') continue;
        for (t = 0; t < 2; ++t) {
            for (k = 0; tops[t][k] && path[i + k] < 0x80 &&
                        vf2_layout_lower((char)path[i + k]) == vf2_layout_lower(tops[t][k]); ++k) {}
            if (!tops[t][k] && (path[i + k] == L'\\' || path[i + k] == L'/')) cut = i;
        }
    }
    if (!cut || cut >= VF2_LAYOUT_CAP) return 0;
    for (i = 0; i + 1 < cut; ++i) root[i] = path[i];
    root[i] = 0;
    got = GetShortPathNameW(root, spelled, VF2_LAYOUT_CAP);
    if (!got || got >= VF2_LAYOUT_CAP) return 0;
    for (i = cut - 1; path[i]; ++i, ++got) {
        if (got + 1 >= VF2_LAYOUT_CAP) return 0;
        spelled[got] = path[i];
    }
    spelled[got] = 0;
    lost = FALSE;
    n = WideCharToMultiByte(CP_ACP, WC_NO_BEST_FIT_CHARS, spelled, -1, ansi, (int)cap, 0, &lost);
    return n > 0 && !lost;
}

/* The same for a wide path (vf2_layout_ansi's spelling of it is what is routed; a path that has none stays). */
static __inline void vf2_layout_file_w(wchar_t *path, unsigned cap) {
    char ansi[VF2_LAYOUT_CAP];
    wchar_t wide[VF2_LAYOUT_CAP];
    unsigned i;
    int n;
    if (!vf2_layout_ansi(path, ansi, sizeof(ansi))) return;
    vf2_layout_file(ansi, sizeof(ansi));
    n = MultiByteToWideChar(CP_ACP, 0, ansi, -1, wide, VF2_LAYOUT_CAP);
    if (n <= 0 || (unsigned)n > cap) return;
    for (i = 0; i < (unsigned)n; ++i) path[i] = wide[i];
}

/* Every folder on the way to `path` (a routed file), made: a writer's, before its file. */
static __inline void vf2_layout_make_parents(const char *path) {
    char at[VF2_LAYOUT_CAP + 64];
    unsigned n = vf2_layout_len(path), i, m = 0;
    if (!vf2_layout_put(at, &m, sizeof(at), path, n)) return;
    for (i = 3; i < n; ++i)
        if (vf2_layout_sep(at[i])) {
            char kept = at[i];
            at[i] = 0;
            vf2_long_CreateDirectory(at, 0);
            at[i] = kept;
        }
}

/* Whether `name`, a file directly in "Patcher\Save <S>", is a kind's file that a wipe of the slot (Start Over, a new
   family) leaves alone, as it leaves the longer layouts' "Virtual Families 2 Patcher Data" (each DLL sorts an earlier
   family's from this one's itself): its older copy and its set-aside files among them. */
static __inline int vf2_layout_wipe_keeps(const char *name) {
    int kind;
    for (kind = 0; kind < VF2_KIND_COUNT; ++kind) {
        const char *kept = vf2_layout_kind_name(kind);
        unsigned n = vf2_layout_len(kept);
        if (!vf2_layout_starts(name, vf2_layout_len(name), kept)) continue;
        if (name[n] == ' ')                                  /* " 21": the older copy's number */
            for (++n; name[n] >= '0' && name[n] <= '9'; ++n) {}
        if (name[n] == '.') return 1;
    }
    return 0;
}

/* The older layout's path of save file `save`'s file of `kind`:
   "<save's folder>\Virtual Families 2 Patcher Data\<Kind>\<save's name><ext>", into out (cap, the nul included).
   0 when `save` has no folder or no name, or the path does not fit. Names only. */
static __inline int vf2_layout_older(const char *save, int kind, char *out, unsigned cap) {
    const char *kindName = vf2_layout_kind_name(kind), *ext = vf2_layout_kind_ext(kind);
    unsigned n = vf2_layout_len(save), cut = n, at = 0;
    if (!kindName) return 0;
    while (cut > 0 && !vf2_layout_sep(save[cut - 1])) --cut;
    if (cut == 0 || cut == n) return 0;
    return vf2_layout_put(out, &at, cap, save, cut) &&
           vf2_layout_put(out, &at, cap, VF2_LAYOUT_DATA "\\", sizeof(VF2_LAYOUT_DATA)) &&
           vf2_layout_put(out, &at, cap, kindName, vf2_layout_len(kindName)) &&
           vf2_layout_put(out, &at, cap, "\\", 1) &&
           vf2_layout_put(out, &at, cap, save + cut, n - cut) &&
           vf2_layout_put(out, &at, cap, ext, vf2_layout_len(ext));
}

/* vf2_layout_older and then vf2_layout_route: where save file `save`'s file of `kind` is read and written. `older`
   (optional, cap too) gets the older path itself. 0 when either does not fit. */
static __inline int vf2_layout_place(const char *save, int kind, char *out, unsigned cap, char *older, char *link,
                                     unsigned linkCap) {
    char path[VF2_LAYOUT_CAP];
    unsigned i;
    if (link && linkCap) link[0] = 0;
    if (!vf2_layout_older(save, kind, path, sizeof(path))) return 0;
    if (older) {
        unsigned n = vf2_layout_len(path);
        if (n + 1 > cap) return 0;
        for (i = 0; i <= n; ++i) older[i] = path[i];
    }
    return vf2_layout_route(path, out, cap, link, linkCap) != VF2_LAYOUT_FAILED;
}

/* The older layout's path of the file at `path`, a short place vf2_layout_route gave
   ("<save>\Patcher\Save <S>\<Kind>[ <n>]<the rest>"), into out (cap): "<save>\Virtual Families 2 Patcher Data\<Kind>\
   Virtual Families 2<n>.ldw<the rest>". Names only. 0 when it is no such path, or it does not fit. */
static __inline int vf2_layout_from_short(const char *path, char *out, unsigned cap) {
    unsigned n = vf2_layout_len(path), cut[3] = { 0, 0, 0 }, k = 0, i, at = 0, len, digits;
    int kind;
    for (i = n; i > 0 && k < 3; --i)
        if (vf2_layout_sep(path[i - 1])) cut[k++] = i - 1;
    if (k < 3 || cut[0] - cut[1] != 7 || !vf2_layout_starts(path + cut[1] + 1, 6, "Save ") ||
        !vf2_layout_is(path + cut[2] + 1, cut[1] - cut[2] - 1, VF2_LAYOUT_SHORT))
        return 0;
    for (kind = 0; kind < VF2_KIND_COUNT; ++kind) {
        const char *name = vf2_layout_kind_name(kind);
        len = vf2_layout_len(name);
        i = cut[0] + 1 + len;
        if (!vf2_layout_starts(path + cut[0] + 1, n - cut[0] - 1, name) || (path[i] != '.' && path[i] != ' ')) continue;
        digits = i;
        if (path[i] == ' ')
            for (++digits; path[digits] >= '0' && path[digits] <= '9'; ++digits) {}
        return path[digits] == '.' && vf2_layout_put(out, &at, cap, path, cut[2] + 1) &&
               vf2_layout_put(out, &at, cap, VF2_LAYOUT_DATA "\\", sizeof(VF2_LAYOUT_DATA)) &&
               vf2_layout_put(out, &at, cap, name, len) && vf2_layout_put(out, &at, cap, "\\Virtual Families 2", 19) &&
               (digits == i ? vf2_layout_put(out, &at, cap, path + cut[0] - 1, 1)
                            : vf2_layout_put(out, &at, cap, path + i + 1, digits - i - 1)) &&
               vf2_layout_put(out, &at, cap, ".ldw", 4) && vf2_layout_put(out, &at, cap, path + digits, n - digits);
    }
    return 0;
}

/* Deletes the file at the short place of `older` (a path of the older layout), never through a link. */
static __inline void vf2_layout_remove_short(const char *older) {
    char unit[VF2_LAYOUT_CAP], rel[VF2_LAYOUT_CAP], at[VF2_LAYOUT_CAP];
    unsigned base = 0, name = 0, n = 0, end;
    int kind = -1, slot = 0, isLink = 0, there;
    if (!vf2_layout_parts(older, &base, &kind, &name, unit, &slot) ||
        !vf2_layout_short_name(kind, slot, older + name, rel, sizeof(rel)) ||
        !vf2_layout_put(at, &n, sizeof(at), older, base) ||
        !vf2_layout_put(at, &n, sizeof(at), VF2_LAYOUT_SHORT "\\", sizeof(VF2_LAYOUT_SHORT)) ||
        !vf2_layout_put(at, &n, sizeof(at), rel, vf2_layout_len(rel)))
        return;
    for (end = base; end <= n; ++end) {
        char kept = at[end];
        if (end < n && kept != '\\') continue;
        at[end] = 0;
        there = vf2_layout_stat(at, 0, &isLink);
        if (isLink || there != (end < n ? VF2_LAYOUT_FOLDER : VF2_LAYOUT_FILE)) return;
        if (end == n) vf2_long_DeleteFile(at);
        at[end] = kept;
    }
}

/* A removal of the file at `older` (a path of the older layout): from the older place and, when it is there (and no
   link is on the way to it), from the save's own place and the short one too, so no earlier copy is read back later. */
static __inline void vf2_layout_remove(const char *older) {
    char own[VF2_LAYOUT_CAP], unit[VF2_LAYOUT_CAP], step[VF2_LAYOUT_CAP];
    unsigned base = 0, name = 0, depth;
    int kind = -1, slot = 0, isLink = 0;
    vf2_long_DeleteFile(older);
    vf2_layout_remove_short(older);
    if (!vf2_layout_parts(older, &base, &kind, &name, unit, &slot) ||
        !vf2_layout_own(older, base, kind, slot, older + name, 5, own, sizeof(own)))
        return;
    for (depth = 1; depth <= 4; ++depth) {
        if (!vf2_layout_own(older, base, kind, slot, unit, depth, step, sizeof(step))) return;
        if (vf2_layout_stat(step, 0, &isLink) != VF2_LAYOUT_FOLDER || isLink) return;   /* not there, or a link */
    }
    if (vf2_layout_stat(own, 0, &isLink) == VF2_LAYOUT_FILE && !isLink) vf2_long_DeleteFile(own);
}

/* The older layout's path of the file at `path`, a place vf2_layout_route gave (any one), into out (cap, the nul
   included): `path` itself, the short place's (vf2_layout_from_short), or, for "<save>\Virtual Families 2 Patcher\Save <S>\Data\<Kind>\<file>",
   "<save>\Virtual Families 2 Patcher Data\<Kind>\<file>". Names only. 0 when it does not fit. */
static __inline int vf2_layout_older_of(const char *path, char *out, unsigned cap) {
    unsigned n = vf2_layout_len(path), cut[5] = { 0, 0, 0, 0, 0 }, k = 0, i, at = 0;
    if (vf2_layout_from_short(path, out, cap)) return 1;
    for (i = n; i > 0 && k < 5; --i)
        if (vf2_layout_sep(path[i - 1])) cut[k++] = i - 1;
    if (k == 5 && vf2_layout_is(path + cut[2] + 1, cut[1] - cut[2] - 1, VF2_LAYOUT_SAVE_DATA) &&
        cut[2] - cut[3] == 7 && vf2_layout_starts(path + cut[3] + 1, 6, "Save ") &&
        vf2_layout_is(path + cut[4] + 1, cut[3] - cut[4] - 1, VF2_LAYOUT_SAVES))
        return vf2_layout_put(out, &at, cap, path, cut[4] + 1) &&
               vf2_layout_put(out, &at, cap, VF2_LAYOUT_DATA, sizeof(VF2_LAYOUT_DATA) - 1) &&
               vf2_layout_put(out, &at, cap, path + cut[1], n - cut[1]);
    return vf2_layout_put(out, &at, cap, path, n);
}

/* A writer moved or removed the file at `routed` (where vf2_layout_route put it: the save's rotation, a file set
   aside): when nothing is there now, the copy the router passed over in the other place (rule 3: one never written
   later) is removed too, as vf2_layout_remove does, so it never becomes the file in its place and is read back as
   this save's (Codex, #775: a Furniture Layers file rotated to the backup, no new one written, and the other place's
   earlier copy adopted at the next load). That copy is what the router answers now; it is removed only when it is an
   ordinary file (never a folder, never through a link: the router never answers a place a link is on the way to).
   Nothing when the file is still there, or when the router answers the place it was. */
static __inline void vf2_layout_moved(const char *routed) {
    char older[VF2_LAYOUT_CAP], again[VF2_LAYOUT_CAP];
    int isLink = 0, place;
    if (!routed || vf2_layout_stat(routed, 0, 0) != VF2_LAYOUT_ABSENT) return;   /* still there (or not examinable) */
    if (!vf2_layout_older_of(routed, older, sizeof(older))) return;
    for (place = 0; place < 2; ++place) {                      /* the two other places it can be in */
        if (vf2_layout_route(older, again, sizeof(again), 0, 0) == VF2_LAYOUT_FAILED) return;
        if (vf2_layout_stat(again, 0, &isLink) != VF2_LAYOUT_FILE || isLink || !vf2_long_DeleteFile(again)) return;
    }
}

/* The writer's log line, right after it wrote `written` (the older place, as vf2_layout_route gave it) because of
   `link` (as vf2_layout_route gave it): src/vf2_save_layout.py LINK_WRITTEN in the same words, its paths relative to
   the save folder (the folder that holds Virtual Families 2 Patcher Data):
   "A link (a junction or a symbolic link) was found at <link>, so <file> was written in the older place, <older
   folder>, instead." English, as every line of the DLLs' own logs (never shown in the game). */
static __inline const char *vf2_layout_link_note(const char *link, const char *written, char *out, unsigned cap) {
    static const char found[] = "A link (a junction or a symbolic link) was found at ", so[] = ", so ",
                      older[] = " was written in the older place, ", instead[] = ", instead.";
    char unit[VF2_LAYOUT_CAP];
    unsigned at = 0, base = 0, name = 0, n = vf2_layout_len(written), cut = n;
    int kind = -1, slot = 0;
    if (!cap) return out;
    out[0] = 0;
    if (vf2_layout_parts(written, &base, &kind, &name, unit, &slot) == 0) {
        /* the save's own place (a link on the way to the short one): the same save folder; else not a save's file,
           the paths as they are */
        char other[VF2_LAYOUT_CAP + VF2_LAYOUT_HELPER_ROOM];
        if (!vf2_layout_older_of(written, other, sizeof(other)) ||
            vf2_layout_parts(other, &base, &kind, &name, unit, &slot) == 0)
            base = 0;                                              /* (`base` is the same in both) */
        while (cut > 0 && !vf2_layout_sep(written[cut - 1])) --cut;
        name = cut;
    }
    vf2_layout_put(out, &at, cap, found, sizeof(found) - 1);
    if (base && vf2_layout_len(link) > base) {
        /* a link under the save folder (always, from vf2_layout_route): relative to it */
        unsigned same = 1, i;
        for (i = 0; i < base; ++i)
            if (vf2_layout_lower(link[i]) != vf2_layout_lower(written[i])) same = 0;
        if (same) link += base;
    }
    vf2_layout_put(out, &at, cap, link, vf2_layout_len(link));
    vf2_layout_put(out, &at, cap, so, sizeof(so) - 1);
    vf2_layout_put(out, &at, cap, written + name, n - name);
    vf2_layout_put(out, &at, cap, older, sizeof(older) - 1);
    vf2_layout_put(out, &at, cap, written + base, name > base ? name - base - 1 : 0);
    vf2_layout_put(out, &at, cap, instead, sizeof(instead) - 1);
    return out;
}

/* Windows' own English words for `error` (FormatMessage's text, without its final period), into `out` (cap): the
   errors a rename beside the file gives from a table, so the line is English on any Windows, as every line of the
   DLLs' own logs; any other from FormatMessage, in English when Windows has it, else in its own language. */
static __inline const char *vf2_layout_error_words(DWORD error, char *out, unsigned cap) {
    static const struct { DWORD code; const char *words; } known[] = {
        { ERROR_FILE_NOT_FOUND, "The system cannot find the file specified" },
        { ERROR_PATH_NOT_FOUND, "The system cannot find the path specified" },
        { ERROR_ACCESS_DENIED, "Access is denied" },
        { ERROR_WRITE_PROTECT, "The media is write protected" },
        { ERROR_NOT_READY, "The device is not ready" },
        { ERROR_SHARING_VIOLATION, "The process cannot access the file because it is being used by another process" },
        { ERROR_LOCK_VIOLATION,
          "The process cannot access the file because another process has locked a portion of the file" },
        { ERROR_FILE_EXISTS, "The file exists" },
        { ERROR_INVALID_NAME, "The filename, directory name, or volume label syntax is incorrect" },
        { ERROR_BAD_PATHNAME, "The specified path is invalid" },
        { ERROR_ALREADY_EXISTS, "Cannot create a file when that file already exists" },
        { ERROR_FILENAME_EXCED_RANGE, "The filename or extension is too long" },
    };
    DWORD n, flags = FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS | FORMAT_MESSAGE_MAX_WIDTH_MASK;
    unsigned i;
    for (i = 0; i < sizeof(known) / sizeof(known[0]); ++i)
        if (known[i].code == error) return known[i].words;
    n = FormatMessageA(flags, 0, error, MAKELANGID(LANG_ENGLISH, SUBLANG_ENGLISH_US), out, cap, 0);
    if (n == 0) n = FormatMessageA(flags, 0, error, 0, out, cap, 0);
    if (n == 0 || n >= cap) return "Windows has no words for it";
    while (n > 0 && (out[n - 1] == ' ' || out[n - 1] == '.' || out[n - 1] == '\r' || out[n - 1] == '\n')) --n;
    out[n] = 0;
    return n ? out : "Windows has no words for it";
}

/* A set-aside that failed is never silent. A DLL sets a save's unreadable file aside beside itself, where it was read
   ("<name less .dat>.unreadable-<k>.dat": never routed, never over another file, never deleted); when that rename
   fails (or no name is left), it logs this line, into out (cap, the nul included), with the file and Windows' error:
       The unreadable file <path> could not be set aside (Windows error <number>: <Windows' words>), so it was kept
       where it is.
   English, as every line of the DLLs' own logs (never shown in the game). The file is then left exactly as it was.
   VF2_LAYOUT_ASIDE_NOTE is room for it with any path a DLL builds. */
#define VF2_LAYOUT_ASIDE_NOTE (VF2_LAYOUT_CAP + 400)
static __inline const char *vf2_layout_aside_note(const char *path, DWORD error, char *out, unsigned cap) {
    static const char file[] = "The unreadable file ", could[] = " could not be set aside (Windows error ",
                      kept[] = "), so it was kept where it is.";
    char number[12], words[256];
    const char *said;
    unsigned at = 0, k = 0;
    DWORD v = error;
    if (!cap) return out;
    out[0] = 0;
    do { number[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < sizeof(number));
    said = vf2_layout_error_words(error, words, sizeof(words));
    vf2_layout_put(out, &at, cap, file, sizeof(file) - 1);
    vf2_layout_put(out, &at, cap, path, vf2_layout_len(path));
    vf2_layout_put(out, &at, cap, could, sizeof(could) - 1);
    while (k) vf2_layout_put(out, &at, cap, &number[--k], 1);
    vf2_layout_put(out, &at, cap, ": ", 2);
    vf2_layout_put(out, &at, cap, said, vf2_layout_len(said));
    vf2_layout_put(out, &at, cap, kept, sizeof(kept) - 1);
    return out;
}

/* The place of a helper file (its name plus `suffix`: ".tmp", ".new", ".revive-tmp") of the file at `path`, a place
   vf2_layout_route gave (either one), into out (cap, the nul included): beside the file, except when the helper's own
   place in the save's own folder is itself a link (a junction or a symbolic link; vf2_save_layout._link_at): it would
   be written through even when its file is ordinary. Then its older place, that link into `link` (linkCap; else ""),
   and with `make` the older layout's two folders made for it. Only `path`'s names are used (never a new answer of
   the router: the file may have moved since), and one question is asked: what is at the helper's own place. */
static __inline int vf2_layout_helper_at(const char *path, const char *suffix, char *out, unsigned cap, char *link,
                                         unsigned linkCap, int make) {
    char older[VF2_LAYOUT_CAP + VF2_LAYOUT_HELPER_ROOM], own[VF2_LAYOUT_CAP + VF2_LAYOUT_HELPER_ROOM];
    char name[VF2_LAYOUT_CAP + VF2_LAYOUT_HELPER_ROOM], unit[VF2_LAYOUT_CAP];
    unsigned n, s, cut[5] = { 0, 0, 0, 0, 0 }, k = 0, i, at = 0, base = 0, nameAt = 0, inOwn = 0;
    int kind = -1, slot = 0, isLink = 0;
    if (!path || !suffix || !out || !link || !cap || !linkCap) return 0;
    out[0] = link[0] = 0;
    n = vf2_layout_len(path);
    s = vf2_layout_len(suffix);
    if (vf2_layout_from_short(path, older, sizeof(older))) {
        /* the short layout: beside the file, or, when that is itself a link, in the older place, its folders made */
        if (!vf2_layout_put(own, &at, sizeof(own), path, n) || !vf2_layout_put(own, &at, sizeof(own), suffix, s))
            return 0;
        k = 0;
        if (vf2_layout_stat(own, 0, &isLink) == VF2_LAYOUT_ABSENT || !isLink)
            return vf2_layout_put(out, &k, cap, own, at);
        if (!vf2_layout_put(link, &k, linkCap, own, at)) return 0;
        if (make) vf2_layout_make_parents(older);
        k = 0;
        return vf2_layout_put(out, &k, cap, older, vf2_layout_len(older)) && vf2_layout_put(out, &k, cap, suffix, s);
    }
    for (i = n; i > 0 && k < 5; --i)
        if (vf2_layout_sep(path[i - 1])) cut[k++] = i - 1;
    /* the file's older path: `path` itself, or, for "<save>\Virtual Families 2 Patcher\Save <S>\Data\<Kind>\<file>",
       "<save>\Virtual Families 2 Patcher Data\<Kind>\<file>" */
    if (k == 5 && vf2_layout_is(path + cut[2] + 1, cut[1] - cut[2] - 1, VF2_LAYOUT_SAVE_DATA) &&
        cut[2] - cut[3] == 7 && vf2_layout_starts(path + cut[3] + 1, 6, "Save ") &&
        vf2_layout_is(path + cut[4] + 1, cut[3] - cut[4] - 1, VF2_LAYOUT_SAVES)) {
        inOwn = 1;
        if (!vf2_layout_put(older, &at, sizeof(older), path, cut[4] + 1) ||
            !vf2_layout_put(older, &at, sizeof(older), VF2_LAYOUT_DATA, sizeof(VF2_LAYOUT_DATA) - 1) ||
            !vf2_layout_put(older, &at, sizeof(older), path + cut[1], n - cut[1]))
            return 0;
    } else if (!vf2_layout_put(older, &at, sizeof(older), path, n)) {
        return 0;
    }
    if (vf2_layout_parts(older, &base, &kind, &nameAt, unit, &slot) &&
        (!inOwn || path[cut[3] + 6] == (char)('0' + slot))) {
        /* the helper's own place in the save's own folder */
        at = 0;
        if (inOwn) {
            if (!vf2_layout_put(own, &at, sizeof(own), path, n) || !vf2_layout_put(own, &at, sizeof(own), suffix, s))
                return 0;
        } else if (!vf2_layout_put(name, &at, sizeof(name), older + nameAt, vf2_layout_len(older + nameAt)) ||
                   !vf2_layout_put(name, &at, sizeof(name), suffix, s) ||
                   !vf2_layout_own(older, base, kind, slot, name, 5, own, sizeof(own))) {
            return 0;
        }
        if (vf2_layout_stat(own, 0, &isLink) != VF2_LAYOUT_ABSENT && isLink) {
            at = 0;
            if (!vf2_layout_put(link, &at, linkCap, own, vf2_layout_len(own))) return 0;
            if (make) {                                   /* the older layout's folder, then its kind's */
                for (i = 0; i < 2; ++i) {
                    unsigned end = i ? nameAt - 1 : base + sizeof(VF2_LAYOUT_DATA) - 1;
                    char kept = older[end];
                    older[end] = 0;
                    vf2_long_CreateDirectory(older, 0);
                    older[end] = kept;
                }
            }
            at = 0;
            return vf2_layout_put(out, &at, cap, older, vf2_layout_len(older)) &&
                   vf2_layout_put(out, &at, cap, suffix, s);
        }
    }
    at = 0;
    return vf2_layout_put(out, &at, cap, path, n) && vf2_layout_put(out, &at, cap, suffix, s);
}

/* A writer's temporary file (its name plus `suffix`) of the file at `path` (where the writer writes it, as
   vf2_layout_route gave it; `fileLink` the link the router gave for the file, or ""), into out (cap, the nul
   included): beside the file, or in the older place when the temporary file's own place in the save's own folder is
   itself a link: then the older layout's two folders are made, and `link` (linkCap) gets that link, else "". After
   writing it and moving it over `path`, the writer logs vf2_layout_link_note(link, out): the Python writer's line for
   that helper (log_written); nothing without a link. With `fileLink` (the file itself is in the older place because
   of it, and the writer logs that) the temporary file is beside it and `link` is "". 0 when a path does not fit; out
   must not be used then. */
static __inline int vf2_layout_temp(const char *path, const char *fileLink, const char *suffix, char *out,
                                    unsigned cap, char *link, unsigned linkCap) {
    unsigned at = 0;
    if (!path || !suffix || !out || !link || !cap || !linkCap) return 0;
    if (fileLink && fileLink[0]) {
        out[0] = link[0] = 0;
        return vf2_layout_put(out, &at, cap, path, vf2_layout_len(path)) &&
               vf2_layout_put(out, &at, cap, suffix, vf2_layout_len(suffix));
    }
    return vf2_layout_helper_at(path, suffix, out, cap, link, linkCap, 1);
}

/* The place of a helper file (its name plus `suffix`) of the file at `path`, as vf2_layout_route gave it with
   `fileLink` (its link, or ""), into out (cap, the nul included): the Python router's route of the helper's older
   place. `link` (linkCap) gets the link log_written names for the helper (the file's first, as _link_at gives it, else
   the helper's own place when that is a link), or "": the helper's line is vf2_layout_link_note(link, out). Nothing is
   made. 0 when a path does not fit; out and link must not be used then. */
static __inline int vf2_layout_helper(const char *path, const char *fileLink, const char *suffix, char *out,
                                      unsigned cap, char *link, unsigned linkCap) {
    unsigned at = 0, k = 0;
    if (!path || !suffix || !out || !link || !cap || !linkCap) return 0;
    if (fileLink && fileLink[0]) {
        out[0] = link[0] = 0;
        return vf2_layout_put(link, &k, linkCap, fileLink, vf2_layout_len(fileLink)) &&
               vf2_layout_put(out, &at, cap, path, vf2_layout_len(path)) &&
               vf2_layout_put(out, &at, cap, suffix, vf2_layout_len(suffix));
    }
    return vf2_layout_helper_at(path, suffix, out, cap, link, linkCap, 0);
}
