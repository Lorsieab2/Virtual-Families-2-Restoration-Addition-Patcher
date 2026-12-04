#!/usr/bin/env python3
"""Prove the Add the Red Ball sites against the B200 executables and emit the companion DLL's header.

    gen_b200_ball_sites.py --b200 "<core>\\Virtual Families 2 - B200.exe" [--write] [--also "<other>.exe" ...]

The B200 image is relocated and each of the 32 matrix variants links to different addresses, so the DLL holds no
address. This tool

* validate(core): reads the CORE variant with pefile and decodes every code pin with capstone, refusing (SiteError)
  unless the bytes are the pinned bytes and whole instructions, and the cross-checks hold: each head calls the
  expected helper at the offset the DLL replaces, both jump tables send category 0Fh to the Flea Market's own cases,
  the item table holds the Ball as the game has it (1 in stock, never used up, $10, lines 39Ah / 39Bh), and the
  string record of line 39Bh is {39Bh, "eString_BallLongDesc", the placeholder, no override};
* resolve(exe, masks): the DLL's algorithm in Python: each DLL pin exactly once in the code, the two call sites, and
  the string record found by its key;
* render_header(core): the C header, a pure function of b200_ball_sites and the core executable.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

from capstone.x86 import X86_OP_IMM

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
import b200_ball_sites as S  # noqa: E402
from gen_b200_refresh_sites import IMAGE_SCN_MEM_WRITE, Exe, SiteError, _md, find_all, pin_mask  # noqa: E402

HEADER = RUNTIME / "native" / "b200ball" / "b200ball_sites.h"

# (pin, offset of the call the DLL replaces, the helper it must call)
CALLS = (("category_count_head", S.COUNT_CALL_OFFSET, "EXPANDED_COUNT"),
         ("category_item_head", S.ITEM_CALL_OFFSET, "EXPANDED_ITEM"))
# (pin, the Flea Market case its jump table must send category 0Fh to)
FLEA_CASES = (("category_count_head", "FLEA_COUNT_CASE"), ("category_item_head", "FLEA_ITEM_CASE"))
HEADER_CONSTANTS = ("FLEA_MARKET_CATEGORY", "BALL_ITEM", "BALL_LONG_DESC_ID", "RECORD_KEY", "RECORD_TEXT",
                    "RECORD_OVERRIDE", "COUNT_CALL_OFFSET", "ITEM_CALL_OFFSET", "BALL_TEXT_ROOM", "STATUS_MAGIC")


def header_name(key: str) -> str:
    """The header's name of a sites constant: BALL_ once (BALL_ITEM stays BALL_ITEM)."""
    return key if key.startswith("BALL_") else "BALL_" + key


def _pin(name: str):
    return next(p for p in S.PINS if p.name == name)


def mask_of(pin, exe: Exe) -> bytes:
    if pin.data:
        m = bytearray(len(pin.bytes))
        for va in exe.relocs:
            if pin.va <= va and va + 4 <= pin.va + len(pin.bytes):
                m[va - pin.va: va - pin.va + 4] = b"\1\1\1\1"
        return bytes(m)
    return pin_mask(pin, exe)


def _whole_instructions(pin) -> list:
    insns = list(_md().disasm(pin.bytes, pin.va))
    if sum(i.size for i in insns) != len(pin.bytes):
        raise SiteError(f"{pin.name}: the pin is not whole instructions")
    return insns


def _table_entry(exe: Exe, pin, entry: int) -> int:
    """The jump table of a head pin (its last instruction, jmp [reg*4 + table]) at `entry`."""
    last = _whole_instructions(pin)[-1]
    if last.mnemonic != "jmp" or last.bytes[:3] != b"\xff\x24\x85":
        raise SiteError(f"{pin.name}: the pin does not end with the category jump table")
    table = struct.unpack("<I", bytes(last.bytes[3:7]))[0]
    return exe.u32(table + 4 * entry)


def _c_string(exe: Exe, va: int, cap: int = 200) -> bytes:
    out = b""
    while len(out) < cap:
        c = exe.read(va + len(out), 1)
        if c == b"\0":
            return out
        out += c
    raise SiteError(f"no string at {va:#x}")


def validate(exe_bytes: bytes) -> dict[str, bytes]:
    """Prove every pin and cross-check on the core variant; the masks of the pins, by name."""
    exe = Exe(exe_bytes)
    masks = {}
    for pin in S.PINS:
        if exe.read(pin.va, len(pin.bytes)) != pin.bytes:
            raise SiteError(f"{pin.name}: the bytes at {pin.va:#x} are not the pinned bytes")
        if not pin.data:
            _whole_instructions(pin)
        masks[pin.name] = mask_of(pin, exe)
    for name, offset, helper in CALLS:
        pin = _pin(name)
        call = next((i for i in _whole_instructions(pin) if i.address == pin.va + offset), None)
        if call is None or call.mnemonic != "call" or call.size != 5 or call.operands[0].type != X86_OP_IMM:
            raise SiteError(f"{name}: no call rel32 at +{offset:#x}")
        if call.operands[0].imm != getattr(S, helper):
            raise SiteError(f"{name}: the head calls {call.operands[0].imm:#x}, not {helper}")
        if pin.va + offset != (S.COUNT_CALL if name == "category_count_head" else S.ITEM_CALL):
            raise SiteError(f"{name}: the call site constant is wrong")
    for name, case in FLEA_CASES:
        if _table_entry(exe, _pin(name), S.FLEA_MARKET_CATEGORY) != getattr(S, case):
            raise SiteError(f"{name}: category {S.FLEA_MARKET_CATEGORY:#x} is not sent to {case}")
    count_case = _whole_instructions(_pin("flea_count_case"))
    if count_case[1].op_str != f"eax, dword ptr [esi + {S.FLEA_COUNT_FIELD:#x}]":
        raise SiteError("flea_count_case: the Flea Market count is not the listed goods' count")
    info = _pin("ball_item_info")
    row = info.va + (S.BALL_ITEM - 1) * S.ITEM_INFO_ROW
    item, stock, uses, price, _z, short, long_, _a, _b = struct.unpack("<9i", exe.read(row, S.ITEM_INFO_ROW))
    if (item, stock, uses, price, short, long_) != (S.BALL_ITEM, 1, -1, 10, S.BALL_SHORT_DESC_ID,
                                                   S.BALL_LONG_DESC_ID):
        raise SiteError("ball_item_info: the item table does not hold the Ball as the game has it")
    rec = S.BALL_LONG_DESC_RECORD
    rid, key, text, override = struct.unpack("<4I", exe.read(rec, S.RECORD_SIZE))
    if rid != S.BALL_LONG_DESC_ID or _c_string(exe, key) != S.BALL_LONG_DESC_KEY.encode() \
            or _c_string(exe, text) != S.BALL_PLACEHOLDER.encode() or override != 0:
        raise SiteError("the string record of line 39Bh is not the Ball's placeholder")
    if resolve(exe_bytes, masks) != {"COUNT_CALL": S.COUNT_CALL, "ITEM_CALL": S.ITEM_CALL,
                                     "BALL_LONG_DESC_RECORD": S.BALL_LONG_DESC_RECORD}:
        raise SiteError("the DLL's algorithm does not find the core variant's own sites")
    return masks


def long_desc_record(exe: Exe) -> int:
    """The DLL's search: the key's bytes (with their zero) exactly once outside the code, then exactly one dword in a
    writable data section that points to them, at RECORD_KEY of a record whose id is line 39Bh."""
    key = S.BALL_LONG_DESC_KEY.encode() + b"\0"
    data = [s for s in exe.sections if not s[3] & 0x20000000 and s[3] & 0x40000000]
    hits = find_all(data, key, bytes(len(key)))
    if len(hits) != 1:
        raise SiteError(f"the key {S.BALL_LONG_DESC_KEY} is found {len(hits)} times")
    pointer = struct.pack("<I", hits[0])
    writable = [s for s in data if s[3] & IMAGE_SCN_MEM_WRITE]
    refs = [va for va in find_all(writable, pointer, bytes(4)) if va % 4 == 0]
    if len(refs) != 1:
        raise SiteError(f"the key's record is found {len(refs)} times")
    record = refs[0] - S.RECORD_KEY
    if exe.u32(record) != S.BALL_LONG_DESC_ID:
        raise SiteError("the key's record is not line 39Bh")
    return record


def resolve(exe_bytes: bytes, masks: dict[str, bytes]) -> dict[str, int]:
    """The DLL's algorithm, on any variant."""
    exe = Exe(exe_bytes)
    found = {}
    for pin in (p for p in S.PINS if p.dll):
        hits = find_all(exe.executable(), pin.bytes, masks[pin.name])
        if len(hits) != 1:
            raise SiteError(f"{pin.name}: found {len(hits)} times")
        found[pin.name] = hits[0]
    out = {}
    for name, offset, _helper in CALLS:
        site = found[name] + offset
        if exe.read(site, 1) != b"\xe8":
            raise SiteError(f"{name}: no call at the derived site")
        target = (site + 5 + struct.unpack("<i", exe.read(site + 1, 4))[0]) & 0xFFFFFFFF
        if not any(va <= target < va + len(raw) for _n, va, raw, _c, _v in exe.executable()):
            raise SiteError(f"{name}: the call's target is outside the code")
        out["COUNT_CALL" if name == "category_count_head" else "ITEM_CALL"] = site
    out["BALL_LONG_DESC_RECORD"] = long_desc_record(exe)
    return out


def render_header(masks: dict[str, bytes]) -> str:
    def arr(b: bytes) -> str:
        return ", ".join(f"0x{x:02X}" for x in b)

    out = ["// Written by runtime/tools/gen_b200_ball_sites.py from runtime/b200_ball_sites.py; do not edit.",
           "#pragma once", ""]
    for key in HEADER_CONSTANTS:
        out.append(f"#define {header_name(key)} 0x{getattr(S, key):X}u")
    out.append(f'#define BALL_LONG_DESC_KEY "{S.BALL_LONG_DESC_KEY}"')
    out.append("")
    out.append("struct BallPin { const unsigned char *bytes; const unsigned char *mask; unsigned len; unsigned call; };")
    names = []
    for pin in (p for p in S.PINS if p.dll):
        out.append(f"static const unsigned char bpin_{pin.name}[] = {{ {arr(pin.bytes)} }};")
        out.append(f"static const unsigned char bpinmask_{pin.name}[] = {{ {arr(masks[pin.name])} }};")
        names.append(pin.name)
    offsets = dict((n, o) for n, o, _h in CALLS)
    out.append("// [0] GetCategoryItemCount's head, [1] GetCategoryItem's head; .call = the offset of the replaced call")
    out.append("static const BallPin BALL_PINS[] = {")
    for name in names:
        out.append(f"    {{ bpin_{name}, bpinmask_{name}, sizeof(bpin_{name}), 0x{offsets[name]:X}u }},")
    out.append("};")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--b200", required=True, type=Path, help="the core variant")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--also", nargs="*", type=Path, default=[])
    args = ap.parse_args(argv)
    masks = validate(args.b200.read_bytes())
    for other in args.also:
        sites = resolve(other.read_bytes(), masks)
        print(f"{other.name}: " + ", ".join(f"{k} {v:#x}" for k, v in sites.items()))
    text = render_header(masks)
    if args.write:
        HEADER.parent.mkdir(parents=True, exist_ok=True)
        HEADER.write_bytes(text.replace("\n", "\r\n").encode("ascii"))
        print(f"wrote {HEADER}")
        return 0
    same = HEADER.is_file() and HEADER.read_bytes().replace(b"\r\n", b"\n") == text.encode("ascii")
    print("up to date" if same else "OUT OF DATE")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
