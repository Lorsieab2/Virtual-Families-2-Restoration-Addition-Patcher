"""HD Upscaled Art: what the companion DLL vf2hdart_b200.dll finds in the B200 Virtual Families 2 executable.

Single source of truth for every function the DLL hooks. Each pin is a WHOLE stock function, taken from the B200
desktop object file the executable is linked from (work/desktop_obj_files); its relocated fields are wildcards.
runtime/tools/gen_b200_hdart_sites.py proves that every pin is in the executable exactly once (the core variant and
every other executable it is given), checks the bytes each hook moves to its trampoline and writes the DLL's header
(runtime/native/b200hdart/b200hdart_sites.h). The DLL holds no game address.

The picture kit 8.0-pre (native/common/upscaled_art.h, the Fish and Plant Tycoon Fix Patcher's, byte for byte) draws
every picture the game puts on its 1024x768 screen a second time, 4x, from the picture's 4x art, on the GPU. These are
the game's own drawing functions it must hear about (docs: the kit-v8 needs survey, Virtual Families 2):

* ldwGameWindowImpl::BlitRectWithAlpha(SDL_Surface *, x, y, left, top, right, bottom, float alpha, float scale,
  bool centred), thiscall, ret 28h: every scaled or faded picture draw (and every person: Skin Tones hooks its entry
  first and swaps a toned row in). Its first 5 bytes are not compared: with Skin Tones on they are Skin Tones' jump,
  and the DLL then goes between Skin Tones and the game (B200Skin_ChainBlit) so it sees the arguments after the swap.
  At alpha 1 and scale 1 the blitter calls SDL_UpperBlit itself: the SDL_UpperBlit import slot sees that draw.
* ldwGameWindowImpl::FillRect(ldwRect &, float r, float g, float b, float a), thiscall, ret 14h: every fill of the
  screen, the daytime haze and the night's dark blue included. It clips the rectangle to the window's clip rectangle
  (this+60h left, +64h top, +68h right, +6Ch bottom); alpha 1 is SDL_FillRect with SDL_MapRGB(trunc(c * 255)), else
  its own blend at weight trunc(a * 255 + 0.5) (the kit's ua_filled draws the same fill into the 4x picture).
* ldwImageImpl::ldwImageImpl(const char *name), thiscall, ret 4: every picture the game loads from a file; this+0
  is its SDL surface afterwards (the kit's ua_loaded: the surface's art is "Upscaled Art\\<name>.png").
* ldwFontImpl::GetImage(ldwColor), thiscall, ret 4: the font's sheet in a colour (the white sheet ANDed with the
  colour, kept per colour at impl+41Ch); the sheet is *(SDL_Surface **)(impl+0Ch)->+0 (the kit's ua_recolored).
  Its entry is written only at the first frame: Unicode Text, which the executable's loader starts after the DLL,
  pins GetImage whole.

The frame needs no pin: the SDL_UpperBlit and SDL_FreeSurface import slots are found by name, and the frame is
chained on vf2sharp_b200.dll's SDL_UpdateTexture and SDL_RenderPresent wrappers (their import slots, by name).
"""
from __future__ import annotations

PATCHER_FOLDER = "Virtual Families 2 Patcher Files"
DLL_NAME = "vf2hdart_b200.dll"
STARTUP = "B200HdArt_Startup"
STATUS_MAGIC = 0x54524448           # 'HDRT'
ART_FOLDER = "Upscaled Art"         # beside the DLL (the kit's FOLDER)
SKIN_DLL = "vf2skin_b200.dll"
SKIN_CHAIN_EXPORT = "B200Skin_ChainBlit"
SHARP_DLL = "vf2sharp_b200.dll"
SCREEN_FIELD = 0x30                 # ldwGameWindowImpl + 30h: the screen (an SDL_Surface)
CLIP_FIELD = 0x60                   # ldwGameWindowImpl + 60h: the clip rectangle (left, top, right, bottom)
FONT_IMAGE_FIELD = 0x0C             # ldwFontImpl + 0Ch: the sheet's ldwImageImpl (its +0: the SDL surface)
SCREEN_W, SCREEN_H = 1024, 768

# (pin name, object file, decorated function name)
FUNCTIONS = (
    ("blit", "ldwGameWindow", "?BlitRectWithAlpha@ldwGameWindowImpl@@AAEXPAUSDL_Surface@@HHHHHHMM_N@Z"),
    ("fill", "ldwGameWindow", "?FillRect@ldwGameWindowImpl@@QAEXAAUldwRect@@MMMM@Z"),
    ("loader", "ldwImageImpl", "??0ldwImageImpl@@QAE@PBD@Z"),
    ("get_image", "ldwFontImpl", "?GetImage@ldwFontImpl@@QAEPAUSDL_Surface@@UldwColor@@@Z"),
)

# A pin's first bytes that are not compared (another companion's jump may be there).
PIN_SKIP = {"blit": 5}

# (site, pin, bytes the entry hook moves to its trampoline: whole, position-independent instructions)
HOOKS = (
    ("BLIT", "blit", bytes.fromhex("558BEC81EC98000000")),       # push ebp; mov ebp,esp; sub esp,98h
    ("FILL", "fill", bytes.fromhex("558BEC83EC30")),             # push ebp; mov ebp,esp; sub esp,30h
    ("LOADER", "loader", bytes.fromhex("558BEC81EC44010000")),   # push ebp; mov ebp,esp; sub esp,144h
    ("GET_IMAGE", "get_image", bytes.fromhex("558BEC83EC14")),   # push ebp; mov ebp,esp; sub esp,14h
)
RET_BYTES = {"blit": 0x28, "fill": 0x14, "loader": 4, "get_image": 4}

# Sites: (site name, pin, how), as runtime/b200_unicode_sites.py: "entry" = the pin's own address; ("call", symbol)
# = the target of every call of the pin to that symbol (they must agree).
SITES = (
    ("BLIT", "blit", "entry"),
    ("FILL", "fill", "entry"),
    ("LOADER", "loader", "entry"),
    ("GET_IMAGE", "get_image", "entry"),
    # the blitter's own fast path and FillRect's plain fill go through these import thunks
    ("UPPER_BLIT_THUNK", "blit", ("call", "_SDL_UpperBlit")),
    ("FILL_RECT_THUNK", "fill", ("call", "_SDL_FillRect")),
)
