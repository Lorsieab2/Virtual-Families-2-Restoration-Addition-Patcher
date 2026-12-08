#!/usr/bin/env python3
"""Prove the Furniture Layering sites against the B200 executables and emit the DLL's header.

    gen_b200_layers_sites.py --b200 "<core>\\Virtual Families 2 - B200.exe" [--write] [--also "<other>.exe" ...]

The same method as gen_b200_mailhint_sites.py (gen_b200_history_sites.py's Exe, pin_mask, find_all and call_target):
validate(core) proves every pin is the pinned bytes and whole instructions and is found exactly once, every call the
DLL retargets is a `call rel32` to the function it expects, every function is found both where the pinned code calls
it (and as its own pin when it has one) with every derivation agreeing, and every layout constant appears as an
operand where the game uses it; resolve(exe, model) is the DLL's algorithm in Python; render_header(model) the sites
header, a pure function of b200_layers_sites and the core executable. tests/test_b200_furniture_layering.py checks the
header is a fresh render. gen_b200_freeplace_sites.py uses the same functions with its own sites module.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
import b200_layers_sites as S  # noqa: E402
import gen_b200_history_sites as G  # noqa: E402

HEADER = RUNTIME / "native" / "b200layers" / "b200layers_sites.h"
PREFIX = "LY"
SiteError = G.SiteError


class Model:
    def __init__(self, sites):
        self.pins = []        # dicts: name, bytes, mask, va
        self.sites = list(sites.ADDRESS_CONSTANTS)
        self.evidence = []    # (site, kind: 'L' the place, 'C' the target of the call there, 'G' the 32-bit value
        #                        there; pin, offset)
        self.call_hooks = []  # (site of the call, function site, kind)


def _pin_index(sites, name: str) -> int:
    for i, p in enumerate(sites.PINS):
        if p.name == name:
            return i
    raise SiteError(f"no pin {name}")


def build_model(core: G.Exe, sites=S) -> Model:
    m = Model(sites)
    for p in sites.PINS:
        if p.how != sites.SEARCH:
            raise SiteError(f"{p.name}: every pin is searched for")
        m.pins.append({"name": p.name, "bytes": p.bytes, "mask": G.pin_mask(p, core), "va": p.va})
    for si, name in enumerate(m.sites):
        found = False
        if name in sites.FUNCTIONS:
            m.evidence.append((si, "L", _pin_index(sites, sites.FUNCTIONS[name]), 0))
            found = True
        for pin, off in sites.CALL_TARGETS.get(name, ()):
            m.evidence.append((si, "C", _pin_index(sites, pin), off))
            found = True
        for pin, off in sites.GLOBALS.get(name, ()):
            m.evidence.append((si, "G", _pin_index(sites, pin), off))
            found = True
        if name in sites.CALL_HOOKS:
            pin, off, _func = sites.CALL_HOOKS[name]
            m.evidence.append((si, "L", _pin_index(sites, pin), off))
            found = True
        if not found:
            raise SiteError(f"{name}: no derivation")
    for name, (_pin, _off, func) in sites.CALL_HOOKS.items():
        m.call_hooks.append((m.sites.index(name), m.sites.index(func), sites.CALL_KINDS[name]))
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


def operands(pin) -> set[int]:
    return {v for i in G._md().disasm(pin.bytes, pin.va) for op in i.operands
            for v in ((op.imm & 0xFFFFFFFF,) if op.type == G.X86_OP_IMM else
                      (op.mem.disp & 0xFFFFFFFF,) if op.type == G.X86_OP_MEM else ())}


def _cross_checks():
    """pin -> operands (immediates or displacements) that must appear in it."""
    return {
        "fm_draw_list": {S.FM_COUNT, S.FM_RECORDS + S.REC_FLAGS, S.FM_RECORD_SIZE, S.FM_HELD, S.FM_SELECTED,
                         S.FM_SELECT_MODE, S.INFO_PRIORITY, S.SELECTED_PRIORITY, S.FURNITURE_ELEMENT,
                         S.REC_Y - S.REC_FLAGS, (S.REC_ITEM - S.REC_FLAGS) & 0xFFFFFFFF},
        "fm_is_legal": {S.FM_HELD, S.FM_RECORDS, S.FM_RECORDS + S.REC_ORIENTATION, S.INFO_FMAP_COUNT,
                        S.INFO_BLOCKS, S.INFO_IMAGE, S.ORIENTATIONS},
        "fm_draw_item_head": {S.INFO_IMAGE},
        "ds_say_line": {S.SAY_LINE_BYTES, S.SAY_TIMER, S.SAY_SECONDS},
    }


def check_common(core: G.Exe, sites) -> None:
    """Every pin is the core executable's bytes, whole instructions, and unique by name."""
    if core.base != sites.IMAGE_BASE:
        raise SiteError(f"image base {core.base:#x} is not {sites.IMAGE_BASE:#x}")
    if not core.relocs:
        raise SiteError("the B200 image has no relocations: the ASLR handling would be untested")
    names = set()
    for pin in sites.PINS:
        if pin.name in names:
            raise SiteError(f"duplicate pin {pin.name}")
        names.add(pin.name)
        if core.read(pin.va, len(pin.bytes)) != pin.bytes:
            raise SiteError(f"{pin.name} at {pin.va:#x}: the executable's bytes differ from the pinned bytes")
        size = sum(i.size for i in G._md().disasm(pin.bytes, pin.va))
        if size != len(pin.bytes):
            raise SiteError(f"{pin.name}: the pin is not whole instructions")


def check_values(core: G.Exe, model: Model, sites, checks: dict) -> dict[str, int]:
    got = resolve(core, model)
    by_name = {p.name: p for p in sites.PINS}
    for name, value in sites.CORE_VALUES.items():
        if got[name] != value:
            raise SiteError(f"{name}: derived {got[name]:#x}, expected {value:#x}")
    for name, (pin, off, _func) in sites.CALL_HOOKS.items():
        if got[name] != by_name[pin].va + off:
            raise SiteError(f"{name}: derived at the wrong place")
    for pin in sites.PINS:
        missing = checks.get(pin.name, set()) - operands(pin)
        if missing:
            raise SiteError(f"{pin.name}: the layout constants {sorted(hex(v) for v in missing)} are not operands")
    return got


def validate(exe_bytes: bytes) -> Model:
    """Prove the core variant; returns the model."""
    core = G.Exe(exe_bytes)
    check_common(core, S)
    model = build_model(core, S)
    got = check_values(core, model, S, _cross_checks())
    draw = next(p for p in S.PINS if p.name == "fm_draw_list")
    # The retargeted AddElement: push [ebx+0Ch] (y); mov ecx, SceneManager; push eax (priority); push edi (index);
    # push 9; call. esi is the manager and edi the index from the loop's start to its end.
    hook = S.CALL_HOOKS["CALL_ADD_ELEMENT"][1]
    if draw.bytes[hook - 12:hook - 9] != bytes.fromhex("FF730C") or draw.bytes[hook - 4:hook] != bytes.fromhex("50576A09"):
        raise SiteError("fm_draw_list: the AddElement call is not AddElement(9, edi, eax, [ebx+0Ch])")
    for i in G._md().disasm(draw.bytes, draw.va):
        off = i.address - draw.va
        if 0x16 <= off < 0xD7:
            _r, written = i.regs_access()
            if any(i.reg_name(r) in ("esi", "edi") for r in written) and not (i.mnemonic == "inc" and i.op_str == "edi"):
                raise SiteError(f"fm_draw_list +{off:#x} writes esi or edi inside the loop")
    say = next(p for p in S.PINS if p.name == "fm_draw_item_head")
    if say.bytes[0x8B] != 0xB9:
        raise SiteError("fm_draw_item_head: the hint line is not mov ecx, DealerSay")
    if got["GS_SAVE"] == got["GS_LOAD"]:
        raise SiteError("Load and Save are the same function")
    vt = got["GS_VTABLE"]
    if core.u32(vt + S.GS_LOAD_VSLOT) != got["GS_LOAD"] or core.u32(vt + S.GS_SAVE_VSLOT) != got["GS_SAVE"]:
        raise SiteError("theGameState's vtable does not hold Load and Save in the slots the DLL hooks")
    return model


def validate_variant(exe_bytes: bytes, model: Model) -> dict[str, int]:
    return resolve(G.Exe(exe_bytes), model)


# ---------------------------------------------------------------- header
def render_header(model: Model, sites=S, prefix=PREFIX, tool="gen_b200_layers_sites.py",
                  module="b200_layers_sites.py") -> str:
    def arr(b: bytes) -> str:
        return ", ".join(f"0x{x:02X}" for x in b)

    p = prefix
    out = [
        f"// GENERATED by runtime/tools/{tool} from runtime/{module}. Do not edit.",
        "// The DLL holds no game address: it searches the live executable for each pinned run (mask 1 = wildcard: a",
        "// relocated field or a call/jmp displacement) and derives every address from where the runs were found. It",
        "// installs nothing unless every pin is found exactly once and every derivation agrees.",
        "#pragma once",
        "",
        f"struct {p}Pin {{ const char *name; unsigned len; const unsigned char *bytes; const unsigned char *mask; }};",
        f"struct {p}Evidence {{ unsigned char site; char kind; unsigned char pin; unsigned offset; }};   // L place, "
        "C call target, G 32-bit value",
        f"struct {p}CallHook {{ unsigned char site; unsigned char function; char kind; }};",
        "",
    ]
    skip = set(sites.CORE_ONLY_CONSTANTS)
    for key in sorted(vars(sites)):
        value = getattr(sites, key)
        if key.isupper() and isinstance(value, int) and not isinstance(value, bool) and key not in skip:
            out.append(f"#define {p}_{key} 0x{value:X}u")
    out.append("")
    out.append(f"enum {p}Site {{")
    for name in model.sites:
        out.append(f"    {p}_SITE_{name},")
    out.append(f"    {p}_SITE_COUNT")
    out.append("};")
    out.append(f"enum {p}PinIndex {{")
    for e in model.pins:
        out.append(f"    {p}_PIN_{e['name']},")
    out.append(f"    {p}_PIN_COUNT")
    out.append("};")
    out.append("")
    for e in model.pins:
        out.append(f"static const unsigned char {p.lower()}pin_{e['name']}[] = {{ {arr(e['bytes'])} }};")
        out.append(f"static const unsigned char {p.lower()}mask_{e['name']}[] = {{ {arr(e['mask'])} }};")
    out.append("")
    out.append(f"static const {p}Pin {p}_PINS[] = {{")
    for e in model.pins:
        out.append(f'    {{ "{e["name"]}", {len(e["bytes"])}u, {p.lower()}pin_{e["name"]}, {p.lower()}mask_{e["name"]} }},')
    out.append("};")
    out.append("")
    out.append(f"static const {p}Evidence {p}_EVIDENCE[] = {{")
    for si, kind, pi, off in model.evidence:
        out.append(f"    {{ {p}_SITE_{model.sites[si]}, '{kind}', {pi}, 0x{off:X}u }},")
    out.append("};")
    out.append(f"static const {p}CallHook {p}_CALL_HOOKS[] = {{")
    for si, func, kind in model.call_hooks:
        out.append(f"    {{ {p}_SITE_{model.sites[si]}, {p}_SITE_{model.sites[func]}, '{kind[0]}' }},")
    out.append("};")
    return "\n".join(out) + "\n"


def run(argv, validate_fn, render_fn, header: Path, pins) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--b200", required=True, help="path to the CORE variant's Virtual Families 2 - B200.exe")
    ap.add_argument("--also", action="append", default=[], help="another executable to prove")
    ap.add_argument("--write", action="store_true", help="rewrite the committed header")
    args = ap.parse_args(argv)
    model = validate_fn(Path(args.b200).read_bytes())
    for other in args.also:
        validate_variant(Path(other).read_bytes(), model)
    text = render_fn(model)
    status = 0
    if args.write:
        header.parent.mkdir(parents=True, exist_ok=True)
        header.write_text(text, newline="\n")
        print(f"wrote {header}")
    elif not header.is_file() or header.read_text() != text:
        print(f"{header.name}: the committed header differs from a fresh render")
        status = 1
    print(f"{len(pins)} pins proved on the core variant, {len(args.also)} other executables resolved")
    return status


def main(argv=None) -> int:
    return run(argv, validate, render_header, HEADER, S.PINS)


if __name__ == "__main__":
    sys.exit(main())
