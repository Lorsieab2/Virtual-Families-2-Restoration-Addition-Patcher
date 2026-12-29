#!/usr/bin/env python3
"""Prove the Full Names on the Details Screen sites against the B200 executables and emit the DLL's header.

    gen_b200_details_sites.py --b200 "<core>\\Virtual Families 2 - B200.exe" [--write] [--also "<other>.exe" ...]

The same method as gen_b200_lastnames_sites.py (gen_b200_history_sites.py's Exe, pin_mask, find_all and
call_target): validate(core) proves every pin is the pinned bytes and whole instructions and is found exactly once,
every call the DLL retargets is a `call rel32` to the function it expects, every function found through a call is
the core variant's, and every layout constant appears as an operand where the game uses it; resolve(exe, model) is
the DLL's algorithm in Python; render_header(model) the sites header, a pure function of b200_details_sites and the
core executable. tests/test_b200_details_names.py checks the header is a fresh render.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
import b200_details_sites as S  # noqa: E402
import gen_b200_history_sites as G  # noqa: E402

HEADER = RUNTIME / "native" / "b200details" / "b200details_sites.h"
SiteError = G.SiteError


class Model:
    def __init__(self):
        self.pins = []        # dicts: name, bytes, mask, va
        self.sites = list(S.ADDRESS_CONSTANTS)
        self.evidence = []    # (site, kind: 'L' the place, 'C' the target of the call there; pin, offset)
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
            raise SiteError(f"{p.name}: every Details pin is searched for")
        m.pins.append({"name": p.name, "bytes": p.bytes, "mask": G.pin_mask(p, core), "va": p.va})
    for si, name in enumerate(m.sites):
        if name in S.FUNCTIONS:
            m.evidence.append((si, "L", _pin_index(S.FUNCTIONS[name]), 0))
        elif name in S.CALL_TARGETS:
            for pin, off in S.CALL_TARGETS[name]:
                m.evidence.append((si, "C", _pin_index(pin), off))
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
        v = at if kind == "L" else G.call_target(exe, at)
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
    return {
        "vs_activate": {S.SCENE_NAME_BOX, S.VILLAGER_NAME},
        "vs_done_keep": {S.SCENE_NAME_BOX, S.NAME_KEEP, neg(0x18)},
        "vs_update_selection": {S.SCENE_NAME_BOX, S.NAME_KEEP, S.VILLAGER_NAME, 0x19, neg(0x18)},
        "box_draw": {S.TEXT_LEFT, S.TEXT_RIGHT, S.TEXT_VISIBLE, S.TEXT_EDITABLE, S.TEXT_FOCUS, S.TEXT_PASSWORD,
                     S.TEXT_TEXT, S.TEXT_FONT, S.TEXT_JUSTIFY, S.TEXT_INSET, S.TEXT_SCALE},
        "impl_set_text": {S.TEXT_TEXT, S.TEXT_EDITABLE, S.TEXT_LIMIT, S.TEXT_PASSWORD},
        # the Family Tree's names: parent 1 at record + 4, parent 2 at record + 0DCh (y + 1Fh); each child at
        # record + 1B8h + k * 0D8h, centred on slot x + 20h
        "df_parents": {0x4, 0xDC, 0x1F},
        "df_child": {S.CHILD_NAME, S.CHILD_SIZE, 0x20, S.SCENE_VIEW, 0x269},
        "df_child_shade": {S.SCENE_VIEW, 0x269},
        "status_name": {S.SCENE_STATUS_NAME, S.VILLAGER_AGE},
        "draw_controls": {S.SCENE_IMPL, S.SCENE_CONTROL_LIST, S.NODE_NEXT},
        "bank_row": {0x2, 0x50},
    }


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
    head = core.read(got["BOX_DRAW"], S.DRAW_STEAL)
    if head != bytes.fromhex("558BEC83EC3856"):
        raise SiteError("ldwTextControlImpl::Draw does not start with push ebp; mov ebp,esp; sub esp,38h; push esi")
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
        "// GENERATED by runtime/tools/gen_b200_details_sites.py from runtime/b200_details_sites.py. Do not edit.",
        "// The DLL holds no game address: it searches the live executable for each pinned run (mask 1 = wildcard: a",
        "// relocated field, a call/jmp displacement, or the leading bytes of an entry another companion DLL may have",
        "// hooked) and derives every address from where the runs were found. It installs nothing unless every pin is",
        "// found exactly once and every derivation agrees.",
        "#pragma once",
        "",
        "struct DnPin { const char *name; unsigned len; const unsigned char *bytes; const unsigned char *mask; };",
        "struct DnEvidence { unsigned char site; char kind; unsigned char pin; unsigned offset; };   // L place, "
        "C call target",
        "struct DnCallHook { unsigned char site; unsigned char function; char kind; };   // f fill, k keep, p c o h tree, s status, r row",
        "",
    ]
    skip = set(S.CORE_ONLY_CONSTANTS)
    for key in sorted(vars(S)):
        value = getattr(S, key)
        if key.isupper() and isinstance(value, int) and not isinstance(value, bool) and key not in skip:
            out.append(f"#define DN_{key} 0x{value:X}u")
    out.append("")
    out.append("enum DnSite {")
    for name in model.sites:
        out.append(f"    DN_SITE_{name},")
    out.append("    DN_SITE_COUNT")
    out.append("};")
    out.append("")
    for e in model.pins:
        out.append(f"static const unsigned char dpin_{e['name']}[] = {{ {arr(e['bytes'])} }};")
        out.append(f"static const unsigned char dmask_{e['name']}[] = {{ {arr(e['mask'])} }};")
    out.append("")
    out.append("static const DnPin DN_PINS[] = {")
    for e in model.pins:
        out.append(f'    {{ "{e["name"]}", {len(e["bytes"])}u, dpin_{e["name"]}, dmask_{e["name"]} }},')
    out.append("};")
    out.append("")
    out.append("static const DnEvidence DN_EVIDENCE[] = {")
    for si, kind, pi, off in model.evidence:
        out.append(f"    {{ DN_SITE_{model.sites[si]}, '{kind}', {pi}, 0x{off:X}u }},")
    out.append("};")
    out.append("static const DnCallHook DN_CALL_HOOKS[] = {")
    for si, func, kind in model.call_hooks:
        out.append(f"    {{ DN_SITE_{model.sites[si]}, DN_SITE_{model.sites[func]}, '{kind[0]}' }},")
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
