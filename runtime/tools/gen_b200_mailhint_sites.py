#!/usr/bin/env python3
"""Prove the Mail Hint Names the Person sites against the B200 executables and emit the DLL's header.

    gen_b200_mailhint_sites.py --b200 "<core>\\Virtual Families 2 - B200.exe" [--write] [--also "<other>.exe" ...]

The same method as gen_b200_details_sites.py (gen_b200_history_sites.py's Exe, pin_mask, find_all and call_target):
validate(core) proves every pin is the pinned bytes and whole instructions and is found exactly once, every call the
DLL retargets is a `call rel32` to the function it expects, every function is found both as its own pin and where the
pinned code calls it, the hint line's id is eString_DropPeepForEmail with its stock English, `edi` is not written
between the selection's load and the retargeted call, and every layout constant appears as an operand where the game
uses it; resolve(exe, model) is the DLL's algorithm in Python; render_header(model) the sites header, a pure function
of b200_mailhint_sites and the core executable. tests/test_b200_mail_hint.py checks the header is a fresh render.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
import b200_mailhint_sites as S  # noqa: E402
import gen_b200_history_sites as G  # noqa: E402

HEADER = RUNTIME / "native" / "b200mailhint" / "b200mailhint_sites.h"
SiteError = G.SiteError

FOCUS_LOAD = 0x1B          # mov edi, [edx + 25CC4h] in ms_mail_click
ENVELOPE_TEST = 0x12C      # the PointOnAnimation call in ms_mail_click


class Model:
    def __init__(self):
        self.pins = []        # dicts: name, bytes, mask, va
        self.sites = list(S.ADDRESS_CONSTANTS)
        self.evidence = []    # (site, kind: 'L' the place, 'C' the target of the call there, 'G' the 32-bit value
        #                        there; pin, offset)
        self.call_hooks = []  # (site of the call, function site, kind)


def _pin_index(name: str) -> int:
    for i, p in enumerate(S.PINS):
        if p.name == name:
            return i
    raise SiteError(f"no pin {name}")


def build_model(core: G.Exe) -> Model:
    m = Model()
    for p in S.PINS:
        if p.how != S.SEARCH:
            raise SiteError(f"{p.name}: every Mail Hint pin is searched for")
        m.pins.append({"name": p.name, "bytes": p.bytes, "mask": G.pin_mask(p, core), "va": p.va})
    for si, name in enumerate(m.sites):
        if name in S.FUNCTIONS:
            m.evidence.append((si, "L", _pin_index(S.FUNCTIONS[name]), 0))
            for pin, off in S.CALL_TARGETS.get(name, ()):
                m.evidence.append((si, "C", _pin_index(pin), off))
        elif name in S.GLOBALS:
            pin, off = S.GLOBALS[name]
            m.evidence.append((si, "G", _pin_index(pin), off))
        else:
            pin, off, _func = S.CALL_HOOKS[name]
            m.evidence.append((si, "L", _pin_index(pin), off))
    for name, (_pin, _off, func) in S.CALL_HOOKS.items():
        m.call_hooks.append((m.sites.index(name), m.sites.index(func), S.CALL_KINDS[name]))
    return m


def locate(exe: G.Exe, model: Model) -> list[int]:
    code = exe.executable()
    loc = []
    for e in model.pins:
        hits = G.find_all(code, e["bytes"], e["mask"])
        if len(hits) != 1:
            raise SiteError(f"{e['name']}: found {len(hits)} times")
        loc.append(hits[0])
    return loc


def resolve(exe: G.Exe, model: Model) -> dict[str, int]:
    """The DLL's algorithm on a stock executable. Returns {constant: VA in this executable}."""
    loc = locate(exe, model)
    value = {}
    for si, kind, pi, off in model.evidence:
        at = loc[pi] + off
        v = at if kind == "L" else G.call_target(exe, at) if kind == "C" else exe.u32(at)
        name = model.sites[si]
        if value.setdefault(name, v) != v:
            raise SiteError(f"{name}: derivations disagree ({value[name]:#x} vs {v:#x})")
    for si, func, _kind in model.call_hooks:
        if G.call_target(exe, value[model.sites[si]]) != value[model.sites[func]]:
            raise SiteError(f"{model.sites[si]}: not a call to {model.sites[func]}")
    return value


def _cross_checks():
    """pin -> operands (immediates or displacements) that must appear in it."""
    neg = lambda v: (-v) & 0xFFFFFFFF  # noqa: E731
    in_esi = S.VILLAGER_ARRAY_OFFSET + S.VILLAGER_LEFT_HOME          # CheckForVillagerClick's esi: villager + 1BB88h
    return {
        "ms_mail_click": {S.GS_FOCUS, S.GS_LAST_FOCUS, S.HINT_ID, S.FLOATING_MAIL, 0xFFFFFFFF},
        "vm_check_click": {S.VILLAGER_STRIDE, in_esi, S.CLICK_SLOTS, 0x1D, neg(S.VILLAGER_LEFT_HOME - S.VILLAGER_ACTIVE),
                           neg(S.VILLAGER_LEFT_HOME - S.VILLAGER_HEALTH),
                           neg(S.VILLAGER_LEFT_HOME - S.VILLAGER_NO_CLICK)},
        "ds_say_line": {S.SAY_LINE_BYTES, S.SAY_TIMER},
        "ds_say_person": {S.SAY_LINE_BYTES, S.SAY_TIMER},
    }


def _edi_kept(pin) -> None:
    """edi is the selection before the click from its load (+1Bh) to the CheckForVillagerClick call (+3Dh): no
    instruction between them writes it, and none branches past the call."""
    hook = S.CALL_HOOKS["CALL_CHECK_CLICK"][1]
    seen_load = False
    for i in G._md().disasm(pin.bytes, pin.va):
        off = i.address - pin.va
        if off == FOCUS_LOAD:
            if i.mnemonic != "mov" or i.op_str != f"edi, dword ptr [edx + {S.GS_FOCUS:#x}]":
                raise SiteError(f"ms_mail_click +{FOCUS_LOAD:#x} is not mov edi, [edx + 25CC4h]: {i.op_str}")
            seen_load = True
            continue
        if not seen_load or off >= hook:
            continue
        _regs_read, regs_written = i.regs_access()
        if any(i.reg_name(r) == "edi" for r in regs_written):
            raise SiteError(f"ms_mail_click +{off:#x} writes edi before the CheckForVillagerClick call")
        if i.mnemonic.startswith("j") and i.operands[0].type == G.X86_OP_IMM and i.operands[0].imm - pin.va > hook:
            raise SiteError(f"ms_mail_click +{off:#x} jumps past the CheckForVillagerClick call")
    if not seen_load:
        raise SiteError("ms_mail_click: the selection's load was not found")
    envelope = next(i for i in G._md().disasm(pin.bytes, pin.va) if i.address - pin.va == ENVELOPE_TEST)
    if envelope.mnemonic != "call":
        raise SiteError("ms_mail_click: the envelope test is not where it was pinned")


def validate(exe_bytes: bytes) -> Model:
    """Prove the core variant; returns the model."""
    core = G.Exe(exe_bytes)
    if core.base != S.IMAGE_BASE:
        raise SiteError(f"image base {core.base:#x} is not {S.IMAGE_BASE:#x}")
    if not core.relocs:
        raise SiteError("the B200 image has no relocations: the ASLR handling would be untested")
    names = set()
    for pin in S.PINS:
        if pin.name in names:
            raise SiteError(f"duplicate pin {pin.name}")
        names.add(pin.name)
        if core.read(pin.va, len(pin.bytes)) != pin.bytes:
            raise SiteError(f"{pin.name} at {pin.va:#x}: the executable's bytes differ from the pinned bytes")
        size = sum(i.size for i in G._md().disasm(pin.bytes, pin.va))
        if size != len(pin.bytes):
            raise SiteError(f"{pin.name}: the pin is not whole instructions")
    model = build_model(core)
    got = resolve(core, model)
    by_name = {p.name: p for p in S.PINS}
    for name, value in S.CORE_VALUES.items():
        if got[name] != value:
            raise SiteError(f"{name}: derived {got[name]:#x}, expected {value:#x}")
    for name, (pin, off, _func) in S.CALL_HOOKS.items():
        if got[name] != by_name[pin].va + off:
            raise SiteError(f"{name}: derived at the wrong place")
    mail = by_name["ms_mail_click"]
    _edi_kept(mail)
    hint_push = S.CALL_HOOKS["CALL_SAY_HINT"][1] - 12     # push -1; push 71Fh; mov ecx, DealerSay; call
    if mail.bytes[hint_push:hint_push + 7] != b"\x6A\xFF\x68" + struct.pack("<I", S.HINT_ID):
        raise SiteError("ms_mail_click: the hint call is not Say(71Fh, -1)")
    table = G._string_table(core)
    if table.get((S.HINT_ID, S.HINT_KEY)) != S.HINT_ENGLISH:
        raise SiteError(f"string {S.HINT_ID:#x} is not {S.HINT_KEY} with its stock English")
    checks = _cross_checks()
    for pin in S.PINS:
        want = checks.get(pin.name, set())
        have = {v for i in G._md().disasm(pin.bytes, pin.va) for op in i.operands
                for v in ((op.imm & 0xFFFFFFFF,) if op.type == G.X86_OP_IMM else
                          (op.mem.disp & 0xFFFFFFFF,) if op.type == G.X86_OP_MEM else ())}
        missing = want - have
        if missing:
            raise SiteError(f"{pin.name}: the layout constants {sorted(hex(v) for v in missing)} are not operands")
    return model


def validate_variant(exe_bytes: bytes, model: Model) -> dict[str, int]:
    return resolve(G.Exe(exe_bytes), model)


# ---------------------------------------------------------------- header
def render_header(model: Model) -> str:
    def arr(b: bytes) -> str:
        return ", ".join(f"0x{x:02X}" for x in b)

    out = [
        "// GENERATED by runtime/tools/gen_b200_mailhint_sites.py from runtime/b200_mailhint_sites.py. Do not edit.",
        "// The DLL holds no game address: it searches the live executable for each pinned run (mask 1 = wildcard: a",
        "// relocated field or a call/jmp displacement) and derives every address from where the runs were found. It",
        "// installs nothing unless every pin is found exactly once and every derivation agrees.",
        "#pragma once",
        "",
        "struct MhPin { const char *name; unsigned len; const unsigned char *bytes; const unsigned char *mask; };",
        "struct MhEvidence { unsigned char site; char kind; unsigned char pin; unsigned offset; };   // L place, "
        "C call target, G 32-bit value",
        "struct MhCallHook { unsigned char site; unsigned char function; char kind; };   // k keep, s say",
        "",
    ]
    skip = set(S.CORE_ONLY_CONSTANTS)
    for key in sorted(vars(S)):
        value = getattr(S, key)
        if key.isupper() and isinstance(value, int) and not isinstance(value, bool) and key not in skip:
            out.append(f"#define MH_{key} 0x{value:X}u")
    out.append("")
    out.append("enum MhSite {")
    for name in model.sites:
        out.append(f"    MH_SITE_{name},")
    out.append("    MH_SITE_COUNT")
    out.append("};")
    out.append("")
    for e in model.pins:
        out.append(f"static const unsigned char mpin_{e['name']}[] = {{ {arr(e['bytes'])} }};")
        out.append(f"static const unsigned char mmask_{e['name']}[] = {{ {arr(e['mask'])} }};")
    out.append("")
    out.append("static const MhPin MH_PINS[] = {")
    for e in model.pins:
        out.append(f'    {{ "{e["name"]}", {len(e["bytes"])}u, mpin_{e["name"]}, mmask_{e["name"]} }},')
    out.append("};")
    out.append("")
    out.append("static const MhEvidence MH_EVIDENCE[] = {")
    for si, kind, pi, off in model.evidence:
        out.append(f"    {{ MH_SITE_{model.sites[si]}, '{kind}', {pi}, 0x{off:X}u }},")
    out.append("};")
    out.append("static const MhCallHook MH_CALL_HOOKS[] = {")
    for si, func, kind in model.call_hooks:
        out.append(f"    {{ MH_SITE_{model.sites[si]}, MH_SITE_{model.sites[func]}, '{kind[0]}' }},")
    out.append("};")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--b200", required=True, help="path to the CORE variant's Virtual Families 2 - B200.exe")
    ap.add_argument("--also", action="append", default=[], help="another executable to prove")
    ap.add_argument("--write", action="store_true", help="rewrite the committed header")
    args = ap.parse_args(argv)
    model = validate(Path(args.b200).read_bytes())
    for other in args.also:
        validate_variant(Path(other).read_bytes(), model)
    text = render_header(model)
    status = 0
    if args.write:
        HEADER.parent.mkdir(parents=True, exist_ok=True)
        HEADER.write_text(text, newline="\n")
        print(f"wrote {HEADER}")
    elif not HEADER.is_file() or HEADER.read_text() != text:
        print(f"{HEADER.name}: the committed header differs from a fresh render")
        status = 1
    print(f"{len(S.PINS)} pins proved on the core variant, {len(args.also)} other executables resolved")
    return status


if __name__ == "__main__":
    sys.exit(main())
