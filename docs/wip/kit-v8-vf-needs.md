# Picture kit v8 "Upscaled Art": what Virtual Families 1 and 2 need

Read-only investigation, 2026-12-10. Nothing was edited, built or committed.

## Sources read (and a warning about the named copies)

- **Kit v8**: Lorsieab2/Fish-and-Plant-Tycoon-Fix-Patcher @ 67acaa9 (`feat/kit-v8`), read with `gh api`:
  `native/common/upscaled_art.h` (cited as **UA.h**), `native/common/upscaled_art_harness.c` (**UA-harness**),
  `native/ftfp_fish_upscaled_art/ftfp_fish_upscaled_art.c` (**FISH**, the reference includer),
  `native/common/sharp_picture.h` (**SP.h**).
- **The two local copies named in the brief are stale.** `<local path>` is on
  `fix/codex-420-followups` @ 655dcf86 (2026-10-05) and has no `runtime/native` DLLs at all.
  `<local path>` is @ 975cfab (release-v0.3.5) and has only `native/vf1fun`. Everything below
  was therefore read from worktrees that sit exactly on `origin/main`:
  - **VF2** = `<local path>` @ d523c2e0 (= origin/main, 2026-12-10). Paths below are relative to it.
  - **VF1** = `<local path>` @ 0975426 (= origin/main, 2026-12-10). Paths below are relative to it.
- **VF2 engine objects**: `work/desktop_obj_files/ldwGameWindow.obj`, `ldwImageImpl.obj`, `ldwFontImpl.obj` (the B200 desktop
  objects), disassembled with MSVC 14.52 `dumpbin /disasm /symbols`. Cited as **GW.obj `Function+offset`**.
- **VF1 executable**: `<local path> Families.exe` (1,146,880 bytes, 1.01.00),
  disassembled with `dumpbin /disasm`. Cited as **VF1.exe `address`**.
- Both repos already carry an **older** `native/common/upscaled_art.h` (VF2 hash 68821EAA..., VF1 hash E8C536B2...): neither has
  `ua_size` or `ua_drew`, and no build script compiles it (grep of `build_b200sharp.bat` and `build_sharp.bat` finds no
  "upscaled"). It must be replaced by the v8 header.

## What the kit assumes (applies to both games)

- `ua_size(w, h)` accepts only 800x600 (tiles 40) or 1024x768 (tiles 32) (UA.h:56-63).
- Surfaces are **SDL surfaces**; with `UA_SDL2` defined as 1, the kit reads `pitch` at +0x10, `format` at +4, `w`/`h` at +8/+0xC,
  `pixels` at +0x14 and `clip_rect` at +0x24 (UA.h:87-95, 107-112). It needs four SDL 2 getters in `ua_fn`:
  `SDL_GetSurfaceBlendMode`, `SDL_GetColorKey`, `SDL_GetSurfaceAlphaMod` and `SDL_GetSurfaceColorMod` (UA.h:114-123; used
  in UA.h:1169-1178).
  Both VF games are SDL 2.0.3 with SDL_Surface images (VF2 b200sharp.c:12-17; VF1 vf1sharp.c:23-28), so **`UA_SDL2 1`**.
  The FT reference is SDL 1.2 (FISH:6-25), so **no VF includer can be copied from FISH as it is**. The *pattern* carries
  over: a loader hook, a hook on the scaled/faded blitter entry plus the `SDL_UpperBlit` import slot with an `in_ex` guard,
  a recolor hook, and the present (FISH:16-25, 76, 115, 130, 183-208).
- `ua_loaded(surface, name)` keys art by the **SDL surface pointer**, with the name as the art file's key (UA.h:599-614, 631+).
- `ua_recolored(surface, parent, rgb)` only describes a copy that is **the same size as its parent** and is the parent
  **times one colour** (UA.h:616-628; the size check is UA.h:951-952). A recolored copy the game later changes is dropped for
  good (UA.h:943).
- `ua_drew(...)` expects a destination rectangle that is **already clipped**, as the game placed it. It is a no-op for
  `UA_DREW_ADD` (UA.h:1238-1279; flags UA.h:1233-1236). Before a blended draw, `ua_sync` must run on the destination
  (UA.h:1030-1048; UA-harness `game_drew`, about lines 293-317).
- Fills, lines and anything else are rebuilt from the screen: the screen is compared with `ua_ref` (UA.h:18-27).
- Present: `ua_show(hwnd, cw, ch, px, py, pw, ph, frame)` presents with its own D3D9Ex device (UA.h:1993-2008). Upscaled
  Art is chosen by `Sharp Picture.ini` `Style=upscaled-art` (UA.h:2024-2031). In FT, Sharp Picture loads
  "Upscaled Art.dll" and calls `FtfpStartup` *after* it has installed itself, so that Upscaled Art chains on Sharp
  Picture's wrappers (SP.h:463-483).

---

## Virtual Families 2 (B200 core and its matrix variants)

### 1. Screen size and the present path

- The game's picture is a fixed **1024x768** ARGB8888 streaming texture. The window is already 1024x768
  (b200sharp.c:12-17). So call **`ua_size(1024, 768)`**: 32x32 tiles, and the kit's tables are sized for it (UA.h:48-51).
- The screen surface is `ldwGameWindowImpl + 0x30` (an SDL_Surface): GW.obj `BlitRectWithAlpha+0x5D`
  (`mov ecx,[eax+30h]`), and b200unicode.cpp:1274.
- The frame is `ldwGameWindowImpl::Update`. It first draws the mouse cursor picture with `Draw(ldwImage*,x,y)` (GW.obj
  `Update+0x9D`), then calls `SDL_UpdateTexture(texture, NULL, screen->pixels, screen->pitch)` (GW.obj `Update+0xDC..+0xE7`,
  pushing `[eax+14h]` then `[eax+10h]`), `SDL_RenderClear`, `SDL_RenderCopy` and `SDL_RenderPresent` (GW.obj
  `Update+0xEF, +0xFE, +0x106`).
- **What the AI 4K filter (vf2sharp_b200.dll) hooks.** It replaces four **import-table entries**: `SDL_UpdateTexture`,
  `RenderClear`, `RenderCopy` and `RenderPresent`. No game address is used: the frame is found by scanning for the import
  thunks (b200sharp.c:38-42, 44-50; wrappers at b200sharp.c:442-472). It installs only if all four entries still hold
  SDL2.dll's own addresses (b200sharp.c:549-554).
  - It is started by vf2outfits_b200.dll at `theGame::Init`, before winrestore and fsmouse (b200outfits.cpp:1053-1057).
  - It exports `B200SharpPicture_Rect` (b200sharp.c:274). vf2fsmouse_b200.dll calls it to map the mouse
    (b200fsmouse.cpp:295-303).
- **Need for Upscaled Art.**
  - Start it from vf2sharp_b200.dll after the four entries are set, as FT's `sp_start_upscaled_art` does (SP.h:463-483).
    vf2sharp today says the upscaled-art style "is not built for this game yet" (b200sharp.c:52-58).
  - Chain on Sharp's `sp_update_texture` (UA's frame pointer = its `pixels`/`pitch` arguments) and on Sharp's
    `sp_render_present` (call `ua_show`).
  - `B200SharpPicture_Rect` must report Upscaled Art's fitted rectangle while Upscaled Art is showing. Otherwise the
    mouse is off whenever the two fits differ. (Unverified: whether `ua_fit`'s rounding equals Sharp's.)

### 2. Draw functions to hook

The engine's whole draw API is in `ldwGameWindow.obj` (dumpbin `/symbols`). The map below comes from the disassembly of
every `Draw*`, `Blit*` and `Fill*` call in GW.obj:

| Path | Ends in | Evidence |
|---|---|---|
| `Draw(ldwImage*,x,y)`, `Draw(ldwImage*,x,y,ldwRect)` (grids at 100%, the cursor, `DrawAdditive`) | `SDL_UpperBlit` | GW.obj Impl::Draw `+` calls at dump lines 7220, 7462 |
| `Draw(...,float alpha)`, `Draw(grid,...,float)`, every `DrawScaled` | `BlitRectWithAlpha` | dump lines 7347, 7598, 9549-10811 |
| `BlitRectWithAlpha` with alpha==1 and scale==1 | `SDL_UpperBlit` (its fast path) | GW.obj `BlitRectWithAlpha+0x89..+0xB1` |
| `DrawTinted` | `BlitRectWithAlphaTinted`, or `DrawScaled` | dump lines 12624, 12646 |
| `DrawString`, `DrawChars`, `DrawStringJustified` | `ldwFontImpl::GetImage(colour)`, then `SDL_UpperBlit` or `BlitRectWithAlpha` | dump lines 7977-8081, 10950-11039, 11505-11796; docs/Transparency Log.txt:4248-4252 |
| `CopyScreenRect`, `SaveScreenRect` | `SDL_UpperBlit` **from the screen** (the destination is not the screen) | dump lines 6562, 14669 |
| `FillRect(rect, r,g,b,a)` | `SDL_FillRect`, or its own blend | dump line 13425; src/vf2_art_house.py:18-28 |
| `DrawAdditive(...)` | **only a plain Draw** (`jmp Impl::Draw`) | GW.obj `DrawAdditive+0x06` |

**Hook A: `ldwGameWindowImpl::BlitRectWithAlpha`** (`?BlitRectWithAlpha@ldwGameWindowImpl@@AAEXPAUSDL_Surface@@HHHHHHMM_N@Z`)

- **Address.** B209 0x476520. There is no fixed address: B200 is relocated and each variant links elsewhere, so use the
  skin DLL's pin `blit` (runtime/b200_skin_sites.py:370-373, HEX_blit; resolved by `Resolve()` per b200skin.cpp:73-78).
- **Convention.** `__thiscall`, `ecx` = ldwGameWindowImpl; `ret 28h` (b200_skin_sites.py:371-373; GW.obj
  `BlitRectWithAlpha+0xC9`). The stack holds:

  | Stack slot | Argument |
  |---|---|
  | `[ebp+8]` | `SDL_Surface *src` |
  | `+0Ch` | x |
  | `+10h` | y |
  | `+14h` | left |
  | `+18h` | top |
  | `+1Ch` | right |
  | `+20h` | bottom |
  | `+24h` | `float alpha` |
  | `+28h` | `float scale` |
  | `+2Ch` | `bool centred` |

  Source: GW.obj `BlitRectWithAlpha+0x13..+0x83, +0x106`.
- **The arguments for `ua_drew`:**
  - `src` = arg 1. **With Skin Tones on, this must be the argument after skin's swap.** See the chain below.
  - `sx` = left, `sy` = top, `sw` = right-left, `sh` = bottom-top. The rectangle is exclusive (GW.obj `+0x3B..+0x41`,
    `+0x55..+0x58`; b200skin.cpp:2361-2362 uses `bottom > (row+1)*cellHeight`).
  - `dw` = trunc(sw*scale) and `dh` = trunc(sh*scale), as floats with cvttss2si (GW.obj `+0xCC..+0xEC`). There is **no**
    16-bit truncation, unlike the kit's `ua_ex_rect` (UA.h:1219). Compute the rectangle in the includer rather than
    calling `ua_ex_rect`.
  - When `centred` is set: dx = x - (dw-sw)/2 and dy = y - (dh-sh)/2, with C signed division (GW.obj `+0x106..+0x11E`).
  - Otherwise dx = x and dy = y.
  - The caller has already clipped to the game's clip rectangle with `ClipRect`/`ScaledClipRect` (every caller: GW.obj
    dump lines 6860-10789). Inside, the blitter only clips to the screen width at `this+8` (`+0x12C`).
  - `alpha` = arg alpha. The game's weight is trunc(alpha*255+0.5) (src/vf2_picture_image.py:344-347), which the kit
    matches (UA.h:1249).
  - `tint` = 0xFFFFFF.
  - `flags` = `UA_DREW_BLEND`.
  - `widen` = 1 when scale != 1, otherwise 0.
  - Scaled pixels: below 1 the game uses a box average, above 1 nearest (src/vf2_picture_image.py:264-341). The kit's
    bilinear art plus the decide pass absorbs the difference.
  - Before the game's code runs, call `ua_sync(dx, dy, dw, dh)`.
- **Fast path.** When alpha==1 and scale==1, the blitter itself calls `SDL_UpperBlit` (`+0xA5..+0xB1`). Keep FISH's
  `in_ex` guard (FISH:76) so that Hook B does not mirror that draw twice.
- **Flip, rotation, additive.**
  - The engine API has **no** flip or rotate draw: no such symbol is in GW.obj's symbol table, and `DrawTriangle` is a
    fill.
  - `DrawAdditive` is a plain draw (GW.obj `DrawAdditive+0x06`).
  - So `FLIP_X`, `FLIP_Y` and `ADD` are never needed. (Unverified: whether patcher-generated code outside the engine
    mirrors pixels by hand.)
- **Existing hook (chain).** **vf2skin_b200.dll** has an entry hook here that steals 9 bytes
  (`push ebp; mov ebp,esp; sub esp,98h`) (b200_skin_sites.py:549; b200skin.cpp:2386-2399).
  - While a toned person is drawn, it rewrites the stack arguments **in place**: `surface` becomes a one-row recolored
    copy, and `top`/`bottom` move up (`Swap`, b200skin.cpp:2297-2306; `SwapBlit` b200skin.cpp:2338-2371).
  - Its `blit` pin has **no** `skip=COMPANION_HOOKED`, so skin needs the stock bytes at this entry
    (b200_skin_sites.py:367, 370-373). **Upscaled Art must install after skin** and chain from skin's `E9`.
  - Chaining on the `E9` puts Upscaled Art in *front* of skin, so it would see the untoned sheet (wrong). It must instead
    see the arguments *after* the swap. Options:
    - (a) skin exports a "blit about to run" callback or the trampoline pointer, so Upscaled Art sits between skin and
      the game (proposal, unverified); or
    - (b) Upscaled Art runs skin's chain on a copy of the stack arguments in its own frame and reads them back after the
      call returns (unverified, fragile).
  - With neither, toned draws push untoned art. The kit's decide pass corrects blocks that are more than UA_TOL off
    (UA.h:24-27), but subtle shading within tolerance would be wrong.
- **Other DLLs that call it** (they do not hook it): b200unicode calls it for see-through glyphs with `scale 1.0`,
  `centred=true` (b200unicode.cpp:1267-1278). Because it calls through the entry, Hook A sees those draws too.

**Hook B: `SDL_UpperBlit` import-table entry** (`_SDL_UpperBlit`)

- Patch the game module's IAT entry by name, as vf2sharp does for its four (b200sharp.c:549-554). No pin is needed.
- `__cdecl (src, srcrect, dst, dstrect)`. Mirror only when `dst` is the screen surface; `CopyScreenRect` and
  `SaveScreenRect` blit *from* the screen. Use `ua_clip_blit`, `ua_before` and `ua_after_blit` as FISH does
  (FISH:183-208; UA.h:1116-1214).
- b200unicode calls `SDL_UpperBlit` through the game's import thunk: its `UPPER_BLIT` site is "the target of draw_string's
  call to `_SDL_UpperBlit`" (runtime/b200_unicode_sites.py:93). So the IAT hook sees its opaque glyphs too. (Inferred: the
  target is a `jmp [slot]` thunk, as its `POLL_EVENT` site is, b200unicode.cpp:293-295.)
- Existing hooks on this entry: **none found** (grep of runtime/native for `SDL_UpperBlit"` finds no slot write).

**Hook C (optional): `ldwGameWindowImpl::BlitRectWithAlphaTinted`** (`(SDL_Surface*, x, y, l, t, r, b, float, float,
ldwColor)`, thiscall, own `SDL_UpperBlit` fast path at GW.obj dump line 3628)

- It is reached only from `DrawTinted` (dump line 12624).
- Unverified: which game code calls `DrawTinted`, and what the tint does. It is not hooked by any VF2 DLL. Without a hook
  it is rebuilt from the screen.

### 3. Image loader and stable identity

- **Loader.** `ldwImageImpl::ldwImageImpl(char const *name)` (`??0ldwImageImpl@@QAE@PBD@Z`):
  - thiscall, `ret 4`; prologue `55 8B EC 81 EC 44 01 00 00` (ldwImageImpl.obj ctor `+0x00..+0x03`, `+0x267`).
  - It loads with `IMG_LoadTyped_RW` (archive, `+0x1AF`) or `IMG_Load` (`+0x1E4`), then `SDL_ConvertSurface` (`+0x23B`).
  - `this+0` is the SDL surface (runtime/b200_skin_sites.py:105, "ldwImageImpl (whose +0 is the SDL surface)").
  - **Hook:** entry hook, then after the original returns call `ua_loaded(*(void**)this, name)`, exactly as FISH:115.
  - **Identity** = `name` (the game's path string), the same key the Images folder uses.
  - A pin must be added (no VF2 DLL pins this function today). Unverified: the B209 address. No VF2 DLL hooks the
    constructor. b200gamelog only notes that it logs (b200gamelog.cpp:12-13).
- **Surfaces made without a name** have no art and are rebuilt from the screen, which is correct: blank
  `ldwImageImpl(int,int,bool)`, snapshots (`GetSnapShot`, `CopyScreenRect`), skin's rows, and unicode's grown sheets.
- **Pictures the game changes after loading** (`SetTransparencyMask`, `SetTransparentColor` in ldwImageImpl.obj) are
  caught by the kit's per-draw comparison (UA.h:935-947).
- **Load timing.** Upscaled Art starts at `theGame::Init` (via outfits, then sharp). Unverified: whether any picture (the
  fonts, the cursor) is loaded before that. Pictures loaded earlier would have no name. If so, a back-fill by walking the
  graphics manager's image table is needed.
- **Art packs.** The patcher replaces and adds many pictures. The kit rejects art whose blocks do not fit the loaded pixels
  (UA_MAX_BAD, UA.h:28-32), so each replaced picture needs its own art.

### 4. Recolor

- **Font colour copies: `ldwFontImpl::GetImage(ldwColor)`** (`?GetImage@ldwFontImpl@@QAEPAUSDL_Surface@@UldwColor@@@Z`).
  - thiscall, `ret 4`; prologue `55 8B EC 83 EC 14`. It keeps a per-colour cache at `impl+0x41C`
    (ldwFontImpl.obj GetImage `+0x00..+0x03`, `+0x36`, `+0x164`).
  - The copy is the white sheet ANDed with (r,g,b,FF) (b200unicode.cpp:669-684; Transparency Log.txt:4250-4252). On a
    white sheet that equals a multiply. ldwColor is 0xAABBGGRR (b200unicode.cpp:675-676).
  - **Call:** `ua_recolored(ret, sheet, ((c&0xFF)<<16)|(c&0xFF00)|((c>>16)&0xFF))`, as FISH:130.
  - The sheet is `*(SDL_Surface**)(*(impl+0x0C))` (b200unicode.cpp:699-701).
  - Pin needed (b200unicode already pins it as `get_image`, b200_unicode_sites.py:69, 86, but only *calls* it,
    b200unicode.cpp:1317, 1365, 1547).
- **Skin Tones (vf2skin_b200.dll).** **`ua_recolored` cannot describe it.**
  - The copy is **one row** of the sheet, so it is a different size (UA.h:951-952 rejects that).
  - The recolor is a **per-pixel masked OKLCh** recolor, not one colour (b200skin.cpp:59-71).
  - It is made lazily inside `RowFor`/`MakeRow` and swapped in at the blit (b200skin.cpp:2241-2252, 2299-2306).
  - Toned people therefore get no art: their blocks come from the screen (AI 4K quality).
  - Getting art for them needs a **new kit call**, for example `ua_derived(row_surface, parent, parent_y, recolor_fn)`, so
    that skin re-runs its recolor on the parent's 4x art row with a 4x mask (proposal, unverified). Agree this with the FP chat.
  - Default/Base Game tone and untoned people draw the game's own sheet and get art.
- **Unicode Text (b200unicode).**
  - It grows the font sheet into a new unnamed surface (b200unicode.cpp:696-724).
  - It remakes every cached tinted copy with its own `Tinted()`, bypassing `GetImage` (b200unicode.cpp:686-694).
  - It keeps colour-emoji cells untinted inside tinted copies (b200unicode.cpp:763, 803).
  - So with it on, text has no art unless unicode itself calls `ua_loaded`/`ua_recolored` for its sheets. Untinted
    emoji inside a "tinted" copy would break the uniform-tint assumption; the decide pass is the only guard.

### 5. Risks and unknowns (VF2)

1. **Full-screen translucent fills erase the art.**
   - By day the weather fills the whole screen grey 0.3 at the haze alpha. At night `CNight::Draw` fills dark blue at
     alpha trunc(178 x darkness + 0.5), then draws lamp copies of the screen back (src/vf2_art_house.py:18-28).
   - Every screen pixel then differs from `ua_ref`, so every block is rebuilt from the screen. **At dusk, at night and
     in haze the whole picture falls back to AI 4K.**
   - Fix: a kit `ua_filled(rect, rgb, alpha)` that mirrors the blend on the GPU. Not in v8 (UA.h:1238-1243 says fills
     need no call).
2. **Skin chain order and post-swap arguments** (Hook A above). Without a skin API, toned people get untoned art
   that only the tolerance check catches.
3. **Bypasses of the main blit:**
   - `FillRect` and its own blend, `DrawLine`, `DrawTriangle`, `SetPixel`, `DrawRaw` (GW.obj symbols);
   - `BlitRectWithAlphaTinted` (Hook C);
   - snapshot and copy draws.
   All are rebuilt from the screen, so the result is correct but not upscaled.
4. **Text.** Stock text is fine with Hooks A, B and the `GetImage` recolor. With Unicode Text or the Unicode-font mode on,
   text has no art (section 4).
5. **Per-variant addresses.**
   - B200 is DYNAMICBASE, and the 32 B205 executables plus B200 link elsewhere (Transparency Log.txt:4259-4261;
     b200unicode.cpp:25-29).
   - Every new site (loader, `GetImage`, Tinted) needs pins from the desktop objects, plus a generator and tests like
     `gen_b200_skin_sites.py`.
   - `SDL_UpperBlit` and the frame need no pins: they go by import name.
6. **MSVC 14.52.**
   - The B212 in-place update compiles the *generated* helpers differently (other registers, moved table fields), and
     skin needed alternative pins for `hol_scene_impl` and `hol_detail_impl` only (b200_skin_sites.py:210-218, 396-402;
     tests/test_b200_skin_tones.py:371-379).
   - The engine functions above come from the prebuilt desktop `.obj` files. Their pins should be identical under 14.51 and
     14.52; skin's `blit` pin has no alternative (inferred, unverified on a 14.52 matrix executable).
   - The Holiday bodies 50-53 are drawn by those generated helpers from their own one-cell pictures (b200_skin_sites.py:42-45).
     They still end in `BlitRectWithAlpha`, so Hook A covers them.
7. **Rotation and scaling.** There is no rotation. Scaling is uniform with truncated sizes and an optional centre; the
   main-screen portrait is drawn at 120% (src/vf2_picture_image.py:276-298).
8. **Mouse mapping** (section 1): `B200SharpPicture_Rect` must follow Upscaled Art's fit.

---

## Virtual Families 1 (1.01.00, fixed addresses)

### 1. Screen size and the present path

- The game's picture is **800x600** ARGB8888 (vf1sharp.c:23-25, 65-66), so call **`ua_size(800, 600)`**.
  - vf1bigwindow.dll makes the *window* 1024x768, but the picture stays 800x600 (vf1sharp.c:37-41).
- The screen surface is `window + 0x30` (vf1text.cpp:498).
- The executable has no ASLR (vf1text.cpp:4-5), so addresses are fixed.
- **Frame routine** 0x404670: `SDL_UpdateTexture`, `RenderClear`, `RenderCopy` and `RenderPresent` at 0x404685, 0x40468E,
  0x40469F and 0x4046A8 (vf1sharp.c:23-28, 64).
- **What the AI 4K filter (vf1sharp.dll) hooks.** The same four import-table entries, all or none: it requires SDL2.dll's
  own addresses there and an 800x600 logical size (vf1sharp.c:30-36, 56-62).
  - It exports `VF1SharpPicture_Rect`; vf1fsmouse.dll asks it for the picture's rectangle (vf1fsmouse.c:187-197).
  - vf1sharp also says "Virtual Families 1 has no Upscaled Art companion yet" (vf1sharp.c:68-71).
- **Need for Upscaled Art:** the same as VF2. Chain after vf1sharp on its UpdateTexture/Present wrappers, and make
  `VF1SharpPicture_Rect` follow Upscaled Art's fit.

### 2. Draw functions to hook

`SDL_UpperBlit` import entry 0x4B2244 (vf1text.cpp:87); thunk at 0x497916 (VF1.exe `00497916: jmp [004B2244]`). Its
callers in the executable:

| Call site | Draw |
|---|---|
| 0x404654 | in 0x4045C0: screen copy into a light's surface, `ret 10h`; the destination is not the screen |
| 0x404C14 | plain blit 0x404BC0 |
| 0x404CFB | BlitRectWithAlpha's fast path |
| 0x406955 | tinted blitter 0x4068A0 |
| 0x4095D0, 0x4097BC | text |

Source: VF1.exe disassembly; patcher/vf1_art_house.py:21-26.

**Hook A: `BlitRectWithAlpha` 0x404C30**

- `__thiscall (window; SDL_Surface*, x, y, ldwRect{l,t,r,b} by value, float alpha, float scale, bool)`
  (vf1text.cpp:91-92, 102). **`ret 28h`, confirmed** at VF1.exe 0x404D0A (its tinted twin 0x4068A0 also ends
  `ret 28h`, VF1.exe 0x406964).
- Prologue `83 EC 5C D9 EE` (`sub esp,5Ch; fldz`, VF1.exe 0x404C30). That is the shape of FT's 0x4041C0 (FISH:53 `83 EC 4C D9 EE`).
- 11 call sites: 0x4087A3, 0x40889C, 0x408A51, 0x408AFE, 0x408BA7, 0x408C60, 0x408D13, 0x408DDC, 0x408EAE, 0x409628 and
  0x409814 (VF1.exe).
- **Semantics** (patcher/vf1_picture_image.py:6-18):
  - scale 1 and alpha 1: `SDL_UpperBlit` (0x404CFB);
  - scale < 1: box average;
  - alpha < 1: alpha weight trunc(alpha*255+0.5).
- **The bool is "centred", confirmed.**
  - VF1.exe 0x404D0D..0x404D25: dw and dh are trunc(w*scale) and trunc(h*scale), computed with x87 `fmul` and `_ftol`
    0x498510.
  - VF1.exe 0x404D41..0x404D65: when the bool is set, x -= (dw-w)/2 and y -= (dh-h)/2, with signed division.
  - This is the same rule as VF2 (GW.obj `+0x106..+0x11E`).
  - The bool is also read at the later `cmp byte ptr [esp+84h]` sites (0x4051AF and others, the stack offsets shifted by
    pushes). Those were not traced (unverified).
- **Arguments for `ua_drew`:** as for VF2, with `in_ex` guarding the fast path's `SDL_UpperBlit`.
- **Existing hook (chain).** **vf1skin.dll** has an entry hook here that steals 5 bytes (vf1skin_sites.h:62, 136).
  - Its pin `blit` covers 19 stock bytes at 0x404C30 (vf1skin_sites.h:115).
  - `BlitHook` rewrites the stacked `BlitArgs` in place (vf1skin.cpp:1966-1968, 2030-2041; trampolines vf1skin.cpp:2742-2754).
  - The same chain-order and post-swap problem applies as in VF2.
- **Start order.** vf1fun starts vf1sharp (vf1fun.cpp:2049-2053) **before** vf1skin (vf1fun.cpp:2091-2092).
  - If Upscaled Art were started from vf1sharp like FT's `sp_start_upscaled_art`, its 0x404C30 hook would go in *before*
    skin's pin check and would break Skin Tones. (Inferred from the pin covering the entry; unverified that the resolver
    rejects the jmp.)
  - Upscaled Art must start **after** `LoadSkinCompanion`.

**Hook B: plain blit 0x404BC0**

- Prologue `83 EC 20`, `ret 1Ch` (VF1.exe 0x404BC0, 0x404C21).
- `__thiscall (window; surface, x, y, l, t, r, b)` (tests/ui_emu.py:12; tests/house_emu.py:152).
- It calls `SDL_UpperBlit` itself (0x404C14), so **the IAT hook alone covers it**.
- Callers: 0x4086FC, 0x408712, 0x408816 and 0x408828 (VF1.exe). These are the map tiles and the meters
  (patcher/vf1_art_house.py:7-9; patcher/vf1_art_meters.py:15).
- No DLL hooks it. Skin's docs say a person's draw never reaches it (docs/SKIN_TONES.md:229-230).

**Hook C: tinted blitter 0x4068A0** (`ret 28h`; its only caller is 0x4091BF)

- This is the greyed-button draw. No code ever sets the needed flag (patcher/vf1_art_ui.py:9-13), so **no hook is needed**.

Flip, rotation and additive: none were found in the draw paths documented in patcher/vf1_art_*.py (unverified for the
whole executable: the symbols are not available).

### 3. Image loader and stable identity

- **`ldwImageImpl(char const *name)` 0x40B350**, thiscall, `ret 4` (tests/fonts_emu.py:14-17; VF1.exe 0x40B598).
  - Prologue `81 EC 40 01 00 00` (VF1.exe 0x40B350). That is **byte-identical to FT's loader stub** `LOADER_STOCK`
    (FISH:51), so FISH's loader hook and `ua_loaded(*(void**)self, name)` (FISH:115) carry over directly.
  - It calls `IMG_Load` through thunk 0x4979E2 at 0x40B509 (VF1.exe; import entry 0x4B2300, vf1text.cpp:88).
  - Callers:

    | Call site | Function |
    |---|---|
    | 0x402826 | in 0x402720, font load |
    | 0x40AC2B | in 0x40ABE0, `ldwImage(name)` |
    | 0x40AFBB | in 0x40AEA0, the two-file heads grid (patcher/vf1_game_art.py:11-14) |

  - No VF1 DLL hooks it. vf1text calls `IMG_Load` directly for its own glyph sheets (native/vf1text/glyph_file.inc:105),
    so those sheets get no name, which is correct.
  - **Identity** = `name`.
- Pictures load lazily through the graphics manager's image table 0x4F2D00. The grid is built on first use
  (patcher/vf1_game_art.py:9-16; vf1skin.cpp:968). Most pictures therefore load after any startup hook.
  - Unverified: fonts and the cursor might load before `VF1Fun_Startup` runs at theGame::Init's slot (vf1sharp.c:50).
  - If they do, they need a back-fill from the image table.

### 4. Recolor

- **Font tint 0x402940**, `__thiscall (font impl, colour)`; white returns the sheet itself, any other colour ANDs every
  pixel with MapRGBA(r,g,b,FF) (vf1text.cpp:20, 103, 253-259).
  - Prologue `83 EC 0C 56 8B F1`, so an entry hook steals 6 bytes (VF1.exe 0x402940).
  - Called at 0x4094BE and 0x4096CA, inside DrawString(n) 0x409450 and DrawString 0x409660 (VF1.exe; vf1text.cpp:25-26).
  - **Call** `ua_recolored(result, sheet, rgb)` when the result is not the sheet itself (FISH:121-130 is the same design).
  - Unverified: where the font impl holds its sheet, the exact byte order of `colour`, and whether 0x402940 caches its copies.
  - With vf1text.dll on, DrawString's entries are replaced (vf1text.cpp:23-34). vf1text keeps its own tinted sheets
    (`TintedSheet`, vf1text.cpp:255-273). It still calls 0x402940 for the game's own letters (vf1text.cpp:103), so hook
    0x402940's **entry**, not its two call sites.
- **Skin Tones (vf1skin.dll)**: the same method as VF2. It uses a one-row recolored copy swapped in at 0x404C30
  (docs/SKIN_TONES.md:211-216), which `ua_recolored` cannot express, so it needs the same new kit call.

### 5. Risks and unknowns (VF1)

1. **Haze and night fills.** The fill 0x403B40 blends on the CPU (callers 0x403EC4, 0x408185, 0x4081B9 and 0x4092BF in
   VF1.exe). The daytime haze fills grey 0.3. The night fills dark blue at alpha trunc(178 x darkness + 0.5) and blits the
   lamp copies back (patcher/vf1_art_house.py:19-26). This is the same whole-screen fallback to AI 4K as VF2.
2. **Start order with vf1skin** (vf1fun.cpp:2052-2053 vs 2091-2092), and the post-swap arguments.
3. **Bypasses:**
   - the line drawer 0x404200 (docs/DIVIDE_BY_ZERO_AUDIT.md:136);
   - the screen copy 0x4045C0 and the mask copy 0x40AD10 (patcher/vf1_art_house.py:21-23);
   - the fill 0x403B40.
   All are rebuilt from the screen.
4. **Text.** The stock text is covered by the IAT hook, Hook A and 0x402940. vf1text's own glyph sheets have no art.
5. **Addresses.** One executable with fixed addresses; no B-version matrix. The 14.52 question does not apply: the
   executable is stock.
6. **`ret 28h` and the centring bool of 0x404C30** are confirmed (see Hook A). Its later per-pixel reads of the bool
   are not traced.
7. **Mouse:** `VF1SharpPicture_Rect` must follow Upscaled Art's fit (vf1fsmouse.c:187-197).
