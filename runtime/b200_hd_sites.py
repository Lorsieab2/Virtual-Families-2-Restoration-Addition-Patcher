"""HD Graphics: the game's drawing routines vf2sharp_b200.dll hooks when HD Graphics is on (HDScale=2 or 4).

The owner (2026-12-11): VF has "the same implementation" as the Virtual Villagers Fun Patcher, whose HD renderer it
is (runtime/native/b200sharp/hd/hd_render_vf2.h). Virtual Families 2 links the same LDW library as Virtual Families 1
(the same functions, arguments, object layouts and returns: ldwGameWindowImpl's +30h screen, +08h/+0Ch size and
+60h..+6Ch clip), compiled again with frame pointers and SSE. Each routine below is the counterpart of one of Virtual
Families 1's hooks (#230 in the Virtual Families 1 Fun Patcher), found by its decorated name in the B200 desktop object
file the executable is linked from (work/desktop_obj_files):

    pin    VF2 routine                                                VF1 #230
    load   ldwImageImpl::ldwImageImpl(const char *)                   H1 the picture loader 0x40B350
    blit   ldwGameWindowImpl::BlitRectWithAlpha                       H2 the Ex blitter 0x404C30
    tint   ldwGameWindowImpl::DrawTinted(ldwImage *, x, y, rect, ...) H3 the tinted blitter 0x408EC0
    fill   ldwGameWindowImpl::FillRect(ldwRect &, r, g, b, a)         H4 the rectangle fill 0x403B40
    line   ldwGameWindowImpl::DrawLine(x1, y1, x2, y2, r, g, b, a)    H5 the line 0x403DD0
    font   ldwFontImpl::GetImage(ldwColor)                            H8 the colored font 0x402940
    gline  ldwGameWindowImpl::DrawLine(x1, y1, x2, y2, ldwColor, a, a) H5b the gradient line 0x404200
    amask  ldwImageImpl::SetTransparencyMask(ldwImage &, x, y, rect *) H5c the alpha copy 0x40B6D0

Each pin is the WHOLE stock function from its object; a relocated field (any relocation of the object) is a
wildcard. runtime/tools/gen_b200_hd_sites.py proves every pin is in the executable exactly once (the core variant and
every other executable it is given), that each starts with the bytes the DLL moves to its trampoline (whole
instructions, nothing relocated), that every return pops what the hook's signature pops, and that the layout the
hooks read is the operands of the game's own code; it writes runtime/native/b200sharp/b200hd_sites.h. The DLL holds
no game address: it finds every pin in the live executable and installs all of them or none.

Who else is at these entries:
* Skin Tones (vf2skin_b200.dll, loaded by the executable's loader before Outfit Pictures, which starts this DLL) writes
  a 9-byte entry jump at BlitRectWithAlpha: the blit pin's first BLIT_SKIP bytes are a wildcard. When that jump is there,
  HD goes after Skin Tones' hook (B200Skin_ChainBlit), so the toned row Skin Tones swaps in is what HD records.
* Unicode Text (vf2unicode_b200.dll, loaded after every other companion) pins ldwFontImpl::GetImage whole: HD writes
  that one entry jump at the first frame, when every companion has started (FONT_AT_FIRST_FRAME).
No other companion's pin covers any of these entries (checked against every *_sites.h when this was written).
"""
from __future__ import annotations

IMAGE_BASE = 0x400000

# (pin name, object file, decorated function name)
FUNCTIONS = (
    ("load", "ldwImageImpl", "??0ldwImageImpl@@QAE@PBD@Z"),
    ("blit", "ldwGameWindow", "?BlitRectWithAlpha@ldwGameWindowImpl@@AAEXPAUSDL_Surface@@HHHHHHMM_N@Z"),
    ("tint", "ldwGameWindow", "?DrawTinted@ldwGameWindowImpl@@QAEXPAVldwImage@@HHUldwRect@@UldwColor@@MM@Z"),
    ("fill", "ldwGameWindow", "?FillRect@ldwGameWindowImpl@@QAEXAAUldwRect@@MMMM@Z"),
    ("line", "ldwGameWindow", "?DrawLine@ldwGameWindowImpl@@QAEXHHHHMMMM@Z"),
    ("font", "ldwFontImpl", "?GetImage@ldwFontImpl@@QAEPAUSDL_Surface@@UldwColor@@@Z"),
    ("gline", "ldwGameWindow", "?DrawLine@ldwGameWindowImpl@@QAEXHHHHUldwColor@@MM@Z"),
    ("amask", "ldwImageImpl", "?SetTransparencyMask@ldwImageImpl@@QAEXAAVldwImage@@HHPAUldwRect@@@Z"),
)

# The bytes each entry hook moves to its trampoline (whole instructions; nothing relocated, nothing relative).
STEAL = {
    "load": "558BEC81EC44010000",   # push ebp; mov ebp, esp; sub esp, 144h
    "blit": "558BEC81EC98000000",   # push ebp; mov ebp, esp; sub esp, 98h (Skin Tones' 9 bytes too)
    "tint": "558BEC83EC34",         # push ebp; mov ebp, esp; sub esp, 34h
    "fill": "558BEC83EC30",         # push ebp; mov ebp, esp; sub esp, 30h
    "line": "558BEC83EC24",         # push ebp; mov ebp, esp; sub esp, 24h
    "font": "558BEC83EC14",         # push ebp; mov ebp, esp; sub esp, 14h
    "gline": "558BEC83EC2C",        # push ebp; mov ebp, esp; sub esp, 2Ch
    "amask": "558BEC83EC14",        # push ebp; mov ebp, esp; sub esp, 14h
}

# What every return of the routine pops (thiscall: its stack arguments), as the hook's signature does.
RETURNS = {
    "load": 0x04,    # name
    "blit": 0x28,    # surface, x, y, left, top, right, bottom, alpha, scale, centered
    "tint": 0x28,    # image, x, y, rect (4), color, alpha, scale
    "fill": 0x14,    # rect *, r, g, b, a
    "line": 0x20,    # x1, y1, x2, y2, r, g, b, a
    "font": 0x04,    # color
    "gline": 0x1C,   # x1, y1, x2, y2, color, alpha at the start, alpha at the end
    "amask": 0x10,   # source image, x, y, rect *
}

# Operands (displacements or immediates) each pin must hold: the layout the hooks read.
OPERANDS = {
    "fill": {0x30, 0x60, 0x64, 0x68, 0x6C},   # the gfx's target and its clip rectangle
    "blit": {0x30, 0x08, 0x0C},               # the gfx's target, its logical width and height
    "tint": {0x30},                           # the gfx's target
    "font": {0x0C, 0x41C},                    # the font's picture (+0Ch -> [0] the surface); its colored copies
    "amask": {0x04},                          # the picture's see-through flag
}

# The SDL imports each pin must call (through the executable's import thunks).
CALLS = {
    "load": {"_SDL_CreateRGBSurface"},        # the stand-in for a missing picture (the hook tells it by the caller)
    "font": {"_SDL_CreateRGBSurface"},        # the colored copy
}

# Runs inside a pin that a build of the patcher may have changed: not compared when searching. The gradient line's
# division (work/patch_mobile_furniture_pack.py, ZERO_LINE_DIVIDE_OFFSET: with Fix Vanilla Game Bugs a zero-length rain
# streak skips the division and draws its one pixel). The hook records a zero-length line as that one pixel either way
# (the stock game would have stopped on the division).
WILD = {
    "gline": ((0x199, 12),),
}

BLIT_SKIP = 9                 # Skin Tones' entry jump at BlitRectWithAlpha: not compared when searching
FONT_AT_FIRST_FRAME = 1       # the GetImage hook is written at the first frame (Unicode Text pins it whole)

GATE_PIN = "blit"             # the entry another companion may hold (Skin Tones)
