#!/usr/bin/env python3
"""Prove the Change Sex and Gender Presentation / Original Looks sites against the B209 executables and emit the two
companion DLLs' header.

    gen_b200_looks_sites.py --core "<core>\\Virtual Families 2 - B209.exe" [--write]
        [--also "<other variant>.exe" ...]

The pin machinery is Family History's (gen_b200_history_sites: Exe, pin_mask, find_all). This tool checks, on the
core and on every --also variant:

* every pin is the pinned bytes at its core address, whole instructions, found exactly once (masked);
* each global is the imm32 of a `mov ecx, imm32` (B9) or `mov eax, [imm32]` (A1) at its offset, and equals the core's
  value on the core;
* each splice is the exact stock compare (b200_looks_sites.SPLICE_BYTES) the stub repeats, a whole instruction at
  least 5 bytes long, and the next instruction up to the setcc that reads its flags leaves the flags alone;
* each rename call (b200_looks_sites.RENAME_CALLS) is a whole 5-byte `call rel32` that calls ft_change_name.

render_header(core) is a pure function of b200_looks_sites and the core executable.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
import b200_looks_sites as S  # noqa: E402
from gen_b200_history_sites import Exe, SiteError, _md, find_all, pin_mask  # noqa: E402

HEADER = RUNTIME / "native" / "b200looks" / "b200looks_sites.h"
# Instructions that may stand between a splice's compare and the setcc that reads it: they write no flag.
FLAG_NEUTRAL = ("mov", "movss", "movd", "lea", "push", "nop")


def _whole_instructions(pin) -> None:
    end = pin.va
    for i in _md().disasm(pin.bytes, pin.va):
        end = i.address + i.size
    if end != pin.va + len(pin.bytes):
        raise SiteError(f"{pin.name}: the pin does not end on an instruction boundary")


def _check_splice(pin) -> None:
    off, n = pin.splice
    want = S.SPLICE_BYTES[pin.name]
    if pin.bytes[off:off + n] != want or n != len(want) or n < 5:
        raise SiteError(f"{pin.name}: the spliced compare is not the stock instruction")
    insns = list(_md().disasm(pin.bytes, pin.va))
    at = [i for i in insns if i.address == pin.va + off]
    if not at or at[0].mnemonic != "cmp" or at[0].size != n:
        raise SiteError(f"{pin.name}: +{off:#x} is not a whole {n}-byte cmp")
    after = [i for i in insns if i.address > at[0].address]
    for i in after:
        if i.mnemonic.startswith("set"):
            return
        if i.mnemonic not in FLAG_NEUTRAL:
            raise SiteError(f"{pin.name}: {i.mnemonic} at {i.address:#x} stands between the compare and its setcc")
    raise SiteError(f"{pin.name}: no setcc follows the compare inside the pin")


def _global(exe: Exe, at: int) -> int:
    raw = exe.read(at - 1, 5)
    if raw[0] not in (0xB9, 0xA1):
        raise SiteError(f"{at:#x}: not the imm32 of mov ecx, imm32 / mov eax, [imm32]")
    return struct.unpack("<I", raw[1:])[0]


def validate(exe_bytes: bytes, core_exe: Exe | None = None) -> dict[str, int]:
    """The address of every pin and global in this executable (the core when core_exe is None; else another variant,
    searched with the core's masks, as the DLL searches)."""
    exe = Exe(exe_bytes)
    core = core_exe is None
    masks = _masks(exe if core else core_exe)
    found: dict[str, int] = {}
    for pin, mask in zip(S.PINS, masks):
        if core:
            if exe.read(pin.va, len(pin.bytes)) != pin.bytes:
                raise SiteError(f"{pin.name}: the core's bytes at {pin.va:#x} are not the pin")
            _whole_instructions(pin)
            if pin.splice:
                _check_splice(pin)
        hits = find_all(exe.sections, pin.bytes, mask)
        if len(hits) != 1:
            raise SiteError(f"{pin.name}: found {len(hits)} times")
        if core and hits[0] != pin.va:
            raise SiteError(f"{pin.name}: found at {hits[0]:#x}, pinned at {pin.va:#x}")
        found[pin.name] = hits[0]
    for name, (pin_name, off) in S.GLOBALS.items():
        value = _global(exe, found[pin_name] + off)
        if core and value != S.CORE_VALUES[name]:
            raise SiteError(f"{name}: {value:#x}, the core's is {S.CORE_VALUES[name]:#x}")
        found[name] = value
    pins = {p.name: p for p in S.PINS}
    for pin_name, off in S.RENAME_CALLS:
        pin = pins[pin_name]
        if core and not any(i.address == pin.va + off and i.size == 5 and i.mnemonic == "call"
                            for i in _md().disasm(pin.bytes, pin.va)):
            raise SiteError(f"{pin_name}: +{off:#x} is not a whole 5-byte call")
        at = found[pin_name] + off
        raw = exe.read(at, 5)
        target = (at + 5 + struct.unpack("<i", raw[1:])[0]) & 0xFFFFFFFF
        if raw[0] != 0xE8 or target != found[S.RENAME_FUNCTION]:
            raise SiteError(f"{pin_name}: +{off:#x} does not call {S.RENAME_FUNCTION}")
    return found


def _masks(core: Exe):
    return [pin_mask(pin, core) for pin in S.PINS]


def _bytes_c(data: bytes) -> str:
    rows = []
    for k in range(0, len(data), 24):
        rows.append("    " + ", ".join(f"0x{b:02X}" for b in data[k:k + 24]) + ",")
    return "\r\n".join(rows)


def render_header(core_bytes: bytes) -> str:
    core = Exe(core_bytes)
    masks = _masks(core)
    out = [
        "// GENERATED by runtime/tools/gen_b200_looks_sites.py from runtime/b200_looks_sites.py.",
        "// Do not edit. The DLLs hold no game address: they search the live executable for each pinned run (mask 1 =",
        "// wildcard: a relocated field, a call/jmp displacement, or the leading bytes of an entry another companion",
        "// DLL may have hooked) and derive every address from where the runs were found. They install nothing unless",
        "// every pin is found exactly once.",
        "#pragma once",
        "",
        "struct LooksPin { const char *name; unsigned len; const unsigned char *bytes; const unsigned char *mask;",
        "                  unsigned splice_offset; unsigned splice_len; };",
        "",
    ]
    for key, value in S.LAYOUT.items():
        out.append(f"#define LOOKS_{key} 0x{value:X}")
    out.append("")
    for name, (pin_name, off) in S.GLOBALS.items():
        index = [p.name for p in S.PINS].index(pin_name)
        out.append(f"#define LOOKS_GLOBAL_{name}_PIN {index}")
        out.append(f"#define LOOKS_GLOBAL_{name}_OFFSET 0x{off:X}")
    out.append("")
    for k, (pin_name, off) in enumerate(S.RENAME_CALLS):
        out.append(f"#define LOOKS_RENAME_CALL{k}_PIN LOOKS_PIN_{pin_name.upper()}")
        out.append(f"#define LOOKS_RENAME_CALL{k}_OFFSET 0x{off:X}")
    out.append(f"#define LOOKS_RENAME_FUNCTION_PIN LOOKS_PIN_{S.RENAME_FUNCTION.upper()}")
    out.append("")
    out.append("enum LooksPinIndex {")
    for p in S.PINS:
        out.append(f"    LOOKS_PIN_{p.name.upper()},")
    out.append("    LOOKS_PIN_COUNT")
    out.append("};")
    out.append("")
    for p, m in zip(S.PINS, masks):
        out.append(f"// {p.name} (core {p.va:#x}): {p.note}")
        out.append(f"static const unsigned char kLooksBytes_{p.name}[{len(p.bytes)}] = {{")
        out.append(_bytes_c(p.bytes))
        out.append("};")
        out.append(f"static const unsigned char kLooksMask_{p.name}[{len(m)}] = {{")
        out.append(_bytes_c(m))
        out.append("};")
    out.append("")
    out.append("static const LooksPin kLooksPins[LOOKS_PIN_COUNT] = {")
    for p in S.PINS:
        off, n = p.splice if p.splice else (0, 0)
        out.append(f"    {{ \"{p.name}\", {len(p.bytes)}u, kLooksBytes_{p.name}, kLooksMask_{p.name}, "
                   f"0x{off:X}u, {n}u }},")
    out.append("};")
    out.append("")
    return "\r\n".join(out) + "\r\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--core", required=True)
    ap.add_argument("--also", action="append", default=[])
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)
    core_bytes = Path(args.core).read_bytes()
    validate(core_bytes)
    core_exe = Exe(core_bytes)
    for other in args.also:
        got = validate(Path(other).read_bytes(), core_exe)
        print(f"{Path(other).name}: " + ", ".join(f"{k} {v:#x}" for k, v in got.items()))
    text = render_header(core_bytes)
    if args.write:
        HEADER.parent.mkdir(parents=True, exist_ok=True)
        HEADER.write_bytes(text.encode("ascii"))
        print(f"wrote {HEADER}")
    elif not HEADER.exists() or HEADER.read_bytes() != text.encode("ascii"):
        print(f"{HEADER} is out of date (run with --write)")
        return 1
    else:
        print(f"{HEADER} is up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
