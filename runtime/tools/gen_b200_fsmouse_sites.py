#!/usr/bin/env python3
"""Prove the full screen mouse sites against the B200 executables and emit the companion DLL's header.

    gen_b200_fsmouse_sites.py --b200 "<core>\\Virtual Families 2 - B210.exe" [--write] [--also "<other>.exe" ...]

The B200 image is relocated and each of the 32 matrix variants links to different addresses, so the DLL holds no
address. This tool

* validate(core): reads the CORE variant with pefile and decodes every pin with capstone, refusing (SiteError) unless
  the bytes are the pinned bytes and whole instructions, every pinned call is `call <thunk>` with the thunk
  `jmp dword ptr [import table entry]` of SDL2.dll's SDL_GetMouseState / SDL_WarpMouseInWindow, the executable imports
  nothing that would let its code convert the mouse itself, and resolve() finds exactly the pinned calls;
* resolve(exe, model, delta): the DLL's algorithm in Python, on the image as Windows maps it `delta` bytes above its
  link base (the relocations applied): the import table entries through the import directory; the one relocated
  reference to each entry, which must be its `jmp [entry]` thunk; no relocated reference to a thunk (no function
  pointer to it); every call/jmp rel32 to a thunk anywhere in the executable sections; every pin found exactly once
  with its pinned calls calling the thunk. The calls found must be exactly the pinned calls;
* render_header(): the C header, a pure function of b200_fsmouse_sites and the core executable.
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
from pathlib import Path

import pefile
from capstone.x86 import X86_OP_IMM

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
import b200_fsmouse_sites as S  # noqa: E402
import gen_b200_refresh_sites as R  # noqa: E402

HEADER = RUNTIME / "native" / "b200fsmouse" / "b200fsmouse_sites.h"
SiteError = R.SiteError
_md = R._md
pin_mask = R.pin_mask
find_all = R.find_all
_CALL_OPCODE = re.compile(rb"[\xE8\xE9]")


class Exe(R.Exe):
    """R.Exe plus its SDL2.dll import table entries, and the image moved `delta` bytes (relocations applied)."""

    def __init__(self, data: bytes, delta: int = 0):
        super().__init__(data)
        self.delta = delta
        self.pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        self.imports = {}
        for entry in getattr(self.pe, "DIRECTORY_ENTRY_IMPORT", []):
            if entry.dll.decode().upper() != "SDL2.DLL":
                continue
            for imp in entry.imports:
                if imp.name:
                    self.imports[imp.name.decode()] = imp.address + delta
        if delta:
            moved = []
            for name, va, raw, ch, vs in self.sections:
                buf = bytearray(raw)
                for r in self.relocs:
                    if va <= r and r + 4 <= va + len(buf):
                        o = r - va
                        struct.pack_into("<I", buf, o, (struct.unpack_from("<I", buf, o)[0] + delta) & 0xFFFFFFFF)
                moved.append((name, va + delta, bytes(buf), ch, vs))
            self.sections = moved
            self.relocs = {r + delta for r in self.relocs}


class Model:
    def __init__(self):
        self.pins = []          # dicts: name, bytes, mask, mouse, warp


def build_model(core: Exe) -> Model:
    m = Model()
    for p in S.PINS:
        m.pins.append({"name": p.name, "bytes": p.bytes, "mask": pin_mask(p, core), "mouse": p.mouse,
                       "warp": p.warp, "va": p.va})
    return m


def _thunk(exe: Exe, slot: int, name: str) -> int:
    """The one relocated reference to an import table entry: the 2nd byte of its `jmp dword ptr [entry]`."""
    refs = sorted(r for r in exe.relocs if exe.u32(r) == slot)
    if len(refs) != 1:
        raise SiteError(f"{name}: its import table entry is referred to {len(refs)} times, not once (its thunk)")
    thunk = refs[0] - 2
    if exe.read(thunk, 2) != b"\xFF\x25":
        raise SiteError(f"{name}: the one reference to its import table entry is not a jmp [entry] thunk")
    if any(exe.u32(r) == thunk for r in exe.relocs):
        raise SiteError(f"{name}: something holds the address of its thunk (a call through a pointer)")
    return thunk


def calls_to(exe: Exe, target: int) -> list[int]:
    """Every E8 / E9 rel32 in the executable sections whose destination is `target` (at every byte offset)."""
    out = []
    for _n, va, raw, _c, _vs in exe.executable():
        for m in _CALL_OPCODE.finditer(raw, 0, max(0, len(raw) - 4)):
            i = m.start()
            if (va + i + 5 + struct.unpack_from("<i", raw, i + 1)[0]) & 0xFFFFFFFF == target:
                out.append(va + i)
    return out


def _calls_target(exe: Exe, site: int, target: int) -> bool:
    b = exe.read(site, 5)
    return b[0] == 0xE8 and (site + 5 + struct.unpack_from("<i", b, 1)[0]) & 0xFFFFFFFF == target


def resolve(exe: Exe, model: Model) -> dict:
    """The DLL's algorithm. Returns the entries, thunks, pins and calls of this executable."""
    for name in (S.MOUSE_STATE_IMPORT, S.WARP_IMPORT):
        if name not in exe.imports:
            raise SiteError(f"the executable does not import {name} from SDL2.dll")
    mouse_slot, warp_slot = exe.imports[S.MOUSE_STATE_IMPORT], exe.imports[S.WARP_IMPORT]
    mouse_thunk = _thunk(exe, mouse_slot, S.MOUSE_STATE_IMPORT)
    warp_thunk = _thunk(exe, warp_slot, S.WARP_IMPORT)
    code = exe.executable()
    pins, want_mouse, want_warp = {}, set(), set()
    for e in model.pins:
        hits = [h for h in find_all(code, e["bytes"], e["mask"])
                if all(_calls_target(exe, h + o, mouse_thunk) for o in e["mouse"])
                and all(_calls_target(exe, h + o, warp_thunk) for o in e["warp"])]
        if len(hits) != 1:
            raise SiteError(f"{e['name']}: found {len(hits)} times")
        pins[e["name"]] = hits[0]
        want_mouse |= {hits[0] + o for o in e["mouse"]}
        want_warp |= {hits[0] + o for o in e["warp"]}
    got_mouse, got_warp = set(calls_to(exe, mouse_thunk)), set(calls_to(exe, warp_thunk))
    if got_mouse != want_mouse:
        raise SiteError(f"{S.MOUSE_STATE_IMPORT}: the executable's calls are not the pinned calls "
                        f"(unknown {sorted(map(hex, got_mouse - want_mouse))}, missing "
                        f"{sorted(map(hex, want_mouse - got_mouse))})")
    if got_warp != want_warp:
        raise SiteError(f"{S.WARP_IMPORT}: the executable's calls are not the pinned calls "
                        f"(unknown {sorted(map(hex, got_warp - want_warp))}, missing "
                        f"{sorted(map(hex, want_warp - got_warp))})")
    return {"mouse_slot": mouse_slot, "warp_slot": warp_slot, "mouse_thunk": mouse_thunk, "warp_thunk": warp_thunk,
            "pins": pins, "mouse_calls": sorted(got_mouse), "warp_calls": sorted(got_warp)}


def validate(exe_bytes: bytes) -> Model:
    """Prove the core variant; returns the model."""
    core = Exe(exe_bytes)
    if core.base != S.IMAGE_BASE:
        raise SiteError(f"image base {core.base:#x} is not {S.IMAGE_BASE:#x}")
    if not core.relocs:
        raise SiteError("the B200 image has no relocations: the ASLR handling would be untested")
    for name in S.CONVERSION_IMPORTS:
        if name in core.imports:
            raise SiteError(f"the executable imports {name}: its code could convert the mouse itself")
    names = set()
    for p in S.PINS:
        if p.name in names:
            raise SiteError(f"duplicate pin {p.name}")
        names.add(p.name)
        if core.read(p.va, len(p.bytes)) != p.bytes:
            raise SiteError(f"{p.name} at {p.va:#x}: the executable's bytes differ from the pinned bytes")
        if sum(i.size for i in _md().disasm(p.bytes, p.va)) != len(p.bytes):
            raise SiteError(f"{p.name}: pinned bytes are not whole instructions")
        if not p.bytes.endswith((b"\xC3", b"\xC2\x04\x00", b"\xC2\x14\x00")):
            raise SiteError(f"{p.name}: the pin does not end with the function's return")
    mouse_thunk = _thunk(core, core.imports[S.MOUSE_STATE_IMPORT], S.MOUSE_STATE_IMPORT)
    warp_thunk = _thunk(core, core.imports[S.WARP_IMPORT], S.WARP_IMPORT)
    for p in S.PINS:
        decoded = {i.address - p.va: i for i in _md().disasm(p.bytes, p.va)}
        for offs, thunk in ((p.mouse, mouse_thunk), (p.warp, warp_thunk)):
            for o in offs:
                i = decoded.get(o)
                if i is None or i.mnemonic != "call" or i.operands[0].type != X86_OP_IMM or i.operands[0].imm != thunk:
                    raise SiteError(f"{p.name}+{o:#x} is not a call of the thunk")
    if S.MOUSE_STATE_CALLS != 10 or S.WARP_CALLS != 1:
        raise SiteError("the pins do not hold the ten SDL_GetMouseState calls and the one warp")
    # The pump hands each answer to ldwEventManager::Get()->HandleMouse(kind, x, y).
    pump = next(p for p in S.PINS if p.name == S.PUMP_PIN)
    decoded = {i.address - pump.va: i for i in _md().disasm(pump.bytes, pump.va)}
    for o in (S.PUMP_CALL_EVENT_MANAGER, S.PUMP_CALL_HANDLE_MOUSE):
        if decoded.get(o) is None or decoded[o].mnemonic != "call":
            raise SiteError(f"the pump has no call at +{o:#x}")
    if set(S.PUMP_KINDS) != set(pump.mouse):
        raise SiteError("the pump's kinds are not its three calls")
    for o, kind in S.PUMP_KINDS.items():
        after = [decoded[k] for k in sorted(decoded) if k > o][:5]
        if not any(i.mnemonic == "push" and i.op_str == str(kind) for i in after):
            raise SiteError(f"the pump's call +{o:#x} is not followed by HandleMouse's kind {kind}")
    model = build_model(core)
    got = resolve(core, model)
    want = {p.name: p.va for p in S.PINS}
    if got["pins"] != want:
        raise SiteError("the pins resolve elsewhere on the core variant")
    for delta in (0x10000, 0x1A0000):        # as Windows may map it: every relocated field moved
        moved = resolve(Exe(exe_bytes, delta), model)
        if moved["pins"] != {k: v + delta for k, v in want.items()}:
            raise SiteError(f"the pins resolve elsewhere when the image is moved by {delta:#x}")
    return model


def validate_variant(exe_bytes: bytes, model: Model) -> dict:
    return resolve(Exe(exe_bytes), model)


def harness_sites(exe_bytes: bytes, model: Model) -> dict:
    """The addresses the window harness needs in this executable, at its link base: the pump, the two calls it
    retargets in its own mapped copy (ldwEventManager::Get, ::HandleMouse) and GetCursorPos."""
    exe = Exe(exe_bytes)
    got = resolve(exe, model)
    pump = got["pins"][S.PUMP_PIN]

    def target(site):
        b = exe.read(site, 5)
        return (site + 5 + struct.unpack_from("<i", b, 1)[0]) & 0xFFFFFFFF
    return {"pump": pump, "event_manager_get": target(pump + S.PUMP_CALL_EVENT_MANAGER),
            "handle_mouse": target(pump + S.PUMP_CALL_HANDLE_MOUSE), "get_cursor_pos": got["pins"]["gw_get_cursor_pos"]}


# ---------------------------------------------------------------- header
def render_header(model: Model) -> str:
    def arr(b) -> str:
        return ", ".join(f"0x{x:02X}" for x in b)

    out = [
        "// GENERATED by runtime/tools/gen_b200_fsmouse_sites.py from runtime/b200_fsmouse_sites.py.",
        "// Do not edit. The DLL holds no game address: it finds each pinned function in the live executable",
        "// (mask 1 = wildcard: a relocated field or a call/jmp displacement), exactly once, with its pinned calls",
        "// calling SDL2.dll's thunk, and installs only when every call of the two thunks in the executable is a",
        "// pinned call.",
        "#pragma once",
        "",
        "struct FsmPin {",
        "    const char *name; unsigned len; const unsigned char *bytes; const unsigned char *mask;",
        "    unsigned mouseCount; const unsigned short *mouse;   // offsets of its SDL_GetMouseState calls",
        "    unsigned warpCount; const unsigned short *warp;     // offsets of its SDL_WarpMouseInWindow calls",
        "};",
        "",
        f"#define FSM_MOUSE_STATE_CALLS {S.MOUSE_STATE_CALLS}u",
        f"#define FSM_WARP_CALLS {S.WARP_CALLS}u",
        f"#define FSM_PIN_COUNT {len(model.pins)}u",
        "",
    ]
    for e in model.pins:
        out.append(f"static const unsigned char fpin_{e['name']}[] = {{ {arr(e['bytes'])} }};")
        out.append(f"static const unsigned char fpinmask_{e['name']}[] = {{ {arr(e['mask'])} }};")
        out.append(f"static const unsigned short fpinmouse_{e['name']}[] = {{ "
                   f"{', '.join(f'0x{o:X}' for o in e['mouse']) or '0'} }};")
        out.append(f"static const unsigned short fpinwarp_{e['name']}[] = {{ "
                   f"{', '.join(f'0x{o:X}' for o in e['warp']) or '0'} }};")
    out.append("")
    out.append("static const FsmPin FSM_PINS[] = {")
    for e in model.pins:
        n = e["name"]
        out.append(f'    {{ "{n}", {len(e["bytes"])}u, fpin_{n}, fpinmask_{n}, {len(e["mouse"])}u, fpinmouse_{n}, '
                   f'{len(e["warp"])}u, fpinwarp_{n} }},')
    out.append("};")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--b200", required=True, help="path to the CORE variant's executable")
    ap.add_argument("--also", action="append", default=[], help="another variant's executable to prove")
    ap.add_argument("--write", action="store_true", help="rewrite the committed header")
    args = ap.parse_args(argv)
    model = validate(Path(args.b200).read_bytes())
    for other in args.also:
        validate_variant(Path(other).read_bytes(), model)
    text = render_header(model)
    if args.write:
        HEADER.parent.mkdir(parents=True, exist_ok=True)
        HEADER.write_text(text, newline="\n")
        print(f"wrote {HEADER}")
    elif not HEADER.is_file() or HEADER.read_text() != text:
        print("the committed header differs from a fresh render")
        return 1
    print(f"{len(S.PINS)} pins proved on the core variant, {len(args.also)} other variants resolved")
    return 0


if __name__ == "__main__":
    sys.exit(main())
