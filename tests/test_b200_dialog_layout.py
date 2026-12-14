"""Every Windows dialog the Virtual Families 2 companion DLLs (and Pick an Event) build: no control on top of another,
none cut off by its window's edge, and its words inside it, at 100%, 125% and 150% display scale, in English and in
French (the owner, 2026-12-08: "Make sure the buttons arent jumbled!!").

* always: each dialog's template is read from its C++ source (the Template's Begin / Item calls, the loops that place
  rows, the helper that adds the Looks area), in dialog units: every control is inside the window; no two controls
  intersect, except a group box and the controls wholly inside it under its caption, and the Custom Event popup's
  Close and choice buttons, which are never shown together (its WM_INITDIALOG says so, and this checks it);
* on Windows: each template is built for real (CreateDialogIndirectParamW, Segoe UI at 9, 11 and 14 points: the
  pixel sizes of 9 points at 100, 125 and 150% display scale), with its words and the longest words its code puts
  in at run time (prices, counters, names), English and French (translations/fr.tsv); every control's pixel box is
  checked as above and every label, button, tick box and group caption is measured in the dialog's own font.
  With VF2_DIALOG_SHOTS set to a folder, a picture of each built window is saved there (PrintWindow).
"""
from __future__ import annotations

import os
import re
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "runtime" / "native"
GENERATOR = ROOT / "work" / "patch_mobile_furniture_pack.py"
FRENCH = ROOT / "translations" / "fr.tsv"
SHOTS = os.environ.get("VF2_DIALOG_SHOTS")

# ----------------------------------------------------------------------------------------- Windows' constants
WIN32 = {
    "BS_PUSHBUTTON": 0x0, "BS_DEFPUSHBUTTON": 0x1, "BS_CHECKBOX": 0x2, "BS_AUTOCHECKBOX": 0x3,
    "BS_RADIOBUTTON": 0x4, "BS_3STATE": 0x5, "BS_AUTO3STATE": 0x6, "BS_GROUPBOX": 0x7, "BS_AUTORADIOBUTTON": 0x9,
    "BS_OWNERDRAW": 0xB, "BS_MULTILINE": 0x2000,
    "SS_LEFT": 0x0, "SS_CENTER": 0x1, "SS_RIGHT": 0x2, "SS_ICON": 0x3, "SS_OWNERDRAW": 0xD, "SS_NOPREFIX": 0x80,
    "ES_LEFT": 0x0, "ES_MULTILINE": 0x4, "ES_AUTOVSCROLL": 0x40, "ES_AUTOHSCROLL": 0x80, "ES_READONLY": 0x800,
    "ES_WANTRETURN": 0x1000, "ES_NUMBER": 0x2000,
    "LBS_NOTIFY": 0x1, "LBS_USETABSTOPS": 0x80, "LBS_NOINTEGRALHEIGHT": 0x100,
    "CBS_DROPDOWN": 0x2, "CBS_DROPDOWNLIST": 0x3,
    "WS_TABSTOP": 0x10000, "WS_GROUP": 0x20000, "WS_HSCROLL": 0x100000, "WS_VSCROLL": 0x200000,
    "WS_BORDER": 0x800000, "WS_CHILD": 0x40000000, "WS_VISIBLE": 0x10000000,
    "IDOK": 1, "IDCANCEL": 2,
    "BUTTON": 0x80, "EDIT": 0x81, "STATIC": 0x82, "LISTBOX": 0x83, "COMBOBOX": 0x85,
}
BUTTON, EDIT, STATIC, LISTBOX, COMBOBOX = 0x80, 0x81, 0x82, 0x83, 0x85


# ----------------------------------------------------------------------------------------- reading the C++
def strip_comments(text: str) -> str:
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            i = text.index("*/", i) + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


TOKEN = re.compile(r'\s*(?:(L?"(?:[^"\\]|\\.)*")|(0[xX][0-9a-fA-F]+|\d+)[uUlL]*|([A-Za-z_]\w*)|'
                   r'(->|<=|>=|==|!=|&&|\|\||\+\+|--|[-+*/%<>?:()\[\],.!~|&=]))')


def tokenize(text: str) -> list[tuple[str, object]]:
    out, i = [], 0
    while i < len(text):
        m = TOKEN.match(text, i)
        if not m:
            if text[i:].strip() == "":
                break
            raise ValueError(f"cannot read {text[i:i + 40]!r}")
        i = m.end()
        if m.group(1) is not None:
            body = m.group(1)[2 if m.group(1).startswith("L") else 1:-1]
            s = body.encode("latin-1", "backslashreplace").decode("unicode_escape") if "\\" in body else body
            out.append(("str", s))
        elif m.group(2) is not None:
            out.append(("num", int(m.group(2), 0)))
        elif m.group(3) is not None:
            out.append(("id", m.group(3)))
        else:
            out.append(("op", m.group(4)))
    return out


class Unknown:
    """A value read at run time (a name, a price): its words are given separately or not measured."""
    def __repr__(self):
        return "?"


UNKNOWN = Unknown()
TYPES = {"int", "unsigned", "long", "DWORD", "WORD", "short", "char", "wchar_t", "const"}


class Expr:
    """A small C expression reader: numbers, strings, names, calls, indexing, the usual operators and ?:."""
    BINARY = [("||",), ("&&",), ("|",), ("&",), ("==", "!="), ("<", "<=", ">", ">="), ("+", "-"), ("*", "/", "%")]

    def __init__(self, text: str, lookup):
        self.t = tokenize(text)
        self.i = 0
        self.lookup = lookup

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else ("end", None)

    def take(self, op=None):
        tok = self.peek()
        if op is not None and tok != ("op", op):
            raise ValueError(f"expected {op}, got {tok}")
        self.i += 1
        return tok

    def parse(self):
        v = self.ternary()
        if self.peek()[0] != "end":
            raise ValueError(f"left over {self.t[self.i:]}")
        return v

    def ternary(self):
        cond = self.binary(0)
        if self.peek() == ("op", "?"):
            self.take()
            a = self.ternary()
            self.take(":")
            b = self.ternary()
            if isinstance(cond, Unknown):
                return UNKNOWN
            return a if cond else b
        return cond

    def binary(self, level):
        if level == len(self.BINARY):
            return self.unary()
        left = self.binary(level + 1)
        while self.peek()[0] == "op" and self.peek()[1] in self.BINARY[level]:
            op = self.take()[1]
            right = self.binary(level + 1)
            if isinstance(left, Unknown) or isinstance(right, Unknown):
                left = UNKNOWN
                continue
            left = {"||": lambda a, b: int(bool(a) or bool(b)), "&&": lambda a, b: int(bool(a) and bool(b)),
                    "|": lambda a, b: a | b, "&": lambda a, b: a & b, "==": lambda a, b: int(a == b),
                    "!=": lambda a, b: int(a != b), "<": lambda a, b: int(a < b), "<=": lambda a, b: int(a <= b),
                    ">": lambda a, b: int(a > b), ">=": lambda a, b: int(a >= b), "+": lambda a, b: a + b,
                    "-": lambda a, b: a - b, "*": lambda a, b: a * b, "/": lambda a, b: int(a / b),
                    "%": lambda a, b: a % b}[op](left, right)
        return left

    def unary(self):
        tok = self.peek()
        if tok in (("op", "-"), ("op", "!"), ("op", "~")):
            self.take()
            v = self.unary()
            if isinstance(v, Unknown):
                return v
            return -v if tok[1] == "-" else int(not v) if tok[1] == "!" else ~v
        if tok == ("op", "(") and self.peek(1)[0] == "id" and self.peek(1)[1] in TYPES:
            while self.take() != ("op", ")"):                      # a cast: (int), (unsigned long), ...
                pass
            return self.unary()
        return self.postfix()

    def postfix(self):
        v = self.primary()
        while True:
            tok = self.peek()
            if tok == ("op", "["):
                self.take()
                k = self.ternary()
                self.take("]")
                v = v[k] if isinstance(v, (list, tuple)) and isinstance(k, int) else UNKNOWN
            elif tok in (("op", "."), ("op", "->")):
                self.take()
                self.take()
                v = UNKNOWN
            else:
                return v

    def primary(self):
        kind, val = self.take()
        if kind == "num":
            return val
        if kind == "str":
            s = val
            while self.peek()[0] == "str":                         # "a" "b" is "ab"
                s += self.take()[1]
            return s
        if kind == "op" and val == "(":
            v = self.ternary()
            self.take(")")
            return v
        if kind == "id":
            if self.peek() == ("op", "("):                         # a call
                self.take()
                args = []
                while self.peek() != ("op", ")"):
                    args.append(self.ternary())
                    if self.peek() == ("op", ","):
                        self.take()
                self.take(")")
                if val in ("TRW", "TRN", "L") and args:
                    return args[0]
                return UNKNOWN
            return self.lookup(val)
        raise ValueError(f"cannot read {kind} {val}")


def split_args(text: str) -> list[str]:
    out, depth, cur, i = [], 0, [], 0
    while i < len(text):
        c = text[i]
        if c == '"':
            j = i + 1
            while text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            cur.append(text[i:j + 1])
            i = j + 1
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    if "".join(cur).strip():
        out.append("".join(cur).strip())
    return out


def matching(text: str, start: int, open_c: str, close_c: str) -> int:
    """The index of the bracket that closes text[start] (strings skipped)."""
    depth, i = 0, start
    while i < len(text):
        c = text[i]
        if c == '"':
            i += 1
            while text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        elif c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("unbalanced")


def statements(body: str) -> list:
    """The statements of a function body: ('for', head, [body]), ('if', [..]), ('block', [..]), ('stmt', text)."""
    out, i, n = [], 0, len(body)
    while i < n:
        while i < n and body[i] in " \t\r\n;":
            i += 1
        if i >= n:
            break
        m = re.match(r"(for|if|while)\s*\(", body[i:])
        if m:
            p = i + m.end() - 1
            q = matching(body, p, "(", ")")
            head = body[p + 1:q]
            rest, used = one_statement(body, q + 1)
            kind = m.group(1)
            node = (kind, head, statements(rest))
            i = used
            if kind == "if":
                m2 = re.match(r"\s*else\b", body[i:])
                if m2:
                    _, i = one_statement(body, i + m2.end())
            out.append(node)
            continue
        if body[i] == "{":
            q = matching(body, i, "{", "}")
            out.append(("block", statements(body[i + 1:q])))
            i = q + 1
            continue
        j, depth = i, 0
        while j < n:
            c = body[j]
            if c == '"':
                j += 1
                while body[j] != '"':
                    j += 2 if body[j] == "\\" else 1
            elif c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
            elif c == ";" and depth == 0:
                break
            j += 1
        out.append(("stmt", body[i:j].strip()))
        i = j + 1
    return out


def one_statement(body: str, i: int) -> tuple[str, int]:
    while body[i] in " \t\r\n":
        i += 1
    if body[i] == "{":
        q = matching(body, i, "{", "}")
        return body[i + 1:q], q + 1
    m = re.match(r"(for|if|while)\s*\(", body[i:])
    if m:
        p = i + m.end() - 1
        q = matching(body, p, "(", ")")
        _, end = one_statement(body, q + 1)
        return body[i:end], end
    j = body.index(";", i)
    while True:                                                       # a ; inside a string or parentheses
        seg = body[i:j]
        if seg.count('"') % 2 == 0 and seg.count("(") == seg.count(")"):
            return seg + ";", j + 1
        j = body.index(";", j + 1)


def function_body(text: str, head: str) -> str:
    start = text.index(head)
    brace = text.index("{", start + len(head))
    return text[brace + 1:matching(text, brace, "{", "}")]


class Constants:
    """Every enum member and named constant of the given sources, evaluated when asked for."""
    def __init__(self, texts: list[str], extra: dict | None = None):
        self.raw: dict[str, str] = {}
        self.values: dict[str, object] = dict(WIN32)
        if extra:
            self.values.update(extra)
        for text in texts:
            for m in re.finditer(r"\benum\b[^{;]*\{([^}]*)\}", text):
                prev = None
                for part in split_args(m.group(1)):
                    if not part:
                        continue
                    name, _, value = part.partition("=")
                    name = name.strip()
                    self.raw.setdefault(name, value.strip() if value else (f"({prev}) + 1" if prev else "0"))
                    prev = name
            for m in re.finditer(r"\bconst\s+(?:unsigned\s+)?(?:int|DWORD|long|unsigned)\s+(?:long\s+)?"
                                 r"((?:\w+\s*=\s*[^,;]+,\s*)*\w+\s*=\s*[^;]+);", text):
                for part in split_args(m.group(1)):
                    name, _, value = part.partition("=")
                    self.raw.setdefault(name.strip(), value.strip())

    def get(self, name: str):
        if name in self.values:
            return self.values[name]
        if name in self.raw:
            self.values[name] = UNKNOWN                               # against loops
            try:
                v = Expr(self.raw[name], self.get).parse()
            except ValueError:
                v = UNKNOWN
            self.values[name] = v
            return v
        return UNKNOWN


class Run:
    """Runs a template function's statements, recording Begin and each Item."""
    def __init__(self, consts: Constants, functions: dict, given: dict, item_call: str, begin_call: str | None):
        self.consts, self.functions, self.given = consts, functions, given
        self.item_call, self.begin_call = item_call, begin_call
        self.size = None
        self.title = None
        self.items: list[dict] = []

    def run(self, nodes, env):
        for node in nodes:
            if node[0] == "block":
                self.run(node[1], env)
            elif node[0] == "if":
                continue                                              # run-time choices: words given separately
            elif node[0] in ("for", "while"):
                init, cond, step = (split_semis(node[1]) + ["", "", ""])[:3]
                self.statement(init, env)
                guard = 0
                while Expr(cond, lambda n: self.value(n, env)).parse():
                    self.run(node[2], env)
                    self.statement(step, env)
                    guard += 1
                    assert guard < 1000, node[1]
            else:
                self.statement(node[1], env)

    def value(self, name, env):
        if name in env:
            return env[name]
        if name in self.given:
            return self.given[name]
        return self.consts.get(name)

    def loose(self, text, env):
        try:
            return Expr(text, lambda n: self.value(n, env)).parse()
        except ValueError:
            return UNKNOWN

    def statement(self, text, env):
        text = text.strip()
        if not text:
            return
        m = re.match(r"(\+\+|--)\s*(\w+)$|(\w+)\s*(\+\+|--)$", text)
        if m:
            name = m.group(2) or m.group(3)
            env[name] += 1 if "++" in text else -1
            return
        m = re.match(r"(?:static\s+)?(?:const\s+)?(?:unsigned\s+)?(?:int|DWORD|long|WORD)\s+(?:long\s+)?(.*)$",
                     text, re.S)
        if m and "=" in m.group(1):
            for part in split_args(m.group(1)):
                name, _, value = part.partition("=")
                env[name.strip()] = self.loose(value, env)
            return
        m = re.match(r"(\w+)\s*=\s*(.*)$", text, re.S)
        if m and "(" not in m.group(1):
            env[m.group(1)] = self.loose(m.group(2), env)
            return
        m = re.match(r"(?:\w+\s*\.\s*)?(\w+)\s*\((.*)\)$", text, re.S)
        if not m:
            return
        call, args = m.group(1), split_args(m.group(2))
        ev = lambda a: Expr(a, lambda n: self.value(n, env)).parse()
        if call == self.item_call:
            cls, style, x, y, w, h = (ev(a) for a in args[:6])
            ident = ev(args[6])
            text_v = ev(args[7])
            self.items.append({"cls": cls, "style": style, "x": x, "y": y, "w": w, "h": h, "id": ident,
                               "id_name": args[6], "text": text_v if isinstance(text_v, str) else None})
        elif call == self.begin_call:
            title = ev(args[0])
            self.title = title if isinstance(title, str) else None
            self.size = (ev(args[1]), ev(args[2]))
        elif call in self.functions:
            params, body = self.functions[call]
            inner = {p: ev(a) for p, a in zip(params, args) if p is not None}
            self.run(statements(body), inner)


def split_semis(head: str) -> list[str]:
    return [p.strip() for p in head.split(";")]


# ----------------------------------------------------------------------------------------- the dialogs
def _src(*parts) -> str:
    return strip_comments((NATIVE.joinpath(*parts)).read_text(encoding="utf-8"))


PRICE = "$1,000,000"   # the longest price shown: Cheat Upgrades go up to $1,000,000


def owned_names() -> list[str]:
    owned = _src("b200story", "owned_upgrades.inc")
    table = owned[owned.index("kOwnedRows[] = {"):]
    table = table[:table.index("};")]
    return re.findall(r'TRN\(L"([^"]*)"\)', table)


def dialogs() -> dict:
    """name -> (title, (w, h), items, run-time words {id name: [(format, args)]}, controls never shown together)."""
    out = {}
    time_src = _src("b200time", "b200time_time.inc")
    story_src = _src("b200story", "b200story.cpp") + _src("b200story", "owned_upgrades.inc") + \
        _src("b200story", "story_looks.inc")
    up_src = _src("b200upgrades", "b200upgrades.cpp")
    ce_src = _src("b200customevents", "b200customevents.cpp") + _src("b200customevents", "b200customevents_writer.inc")
    gen = strip_comments(GENERATOR.read_text(encoding="utf-8"))
    gen = gen[gen.index("// Pick an Event") if "// Pick an Event" in gen else 0:]
    pick_start = GENERATOR.read_text(encoding="utf-8")
    pick_src = pick_start[pick_start.index("static const int kVF2PickDialogWidth"):]
    pick_src = strip_comments(pick_src[:pick_src.index("// The dialog over the listed events:")])

    def build(name, src, head, given=None, runtime=None, exclusive=(), item="Item", begin="Begin", extra=None,
              functions=None):
        consts = Constants([src], extra)
        r = Run(consts, functions or {}, given or {}, item, begin)
        r.run(statements(function_body(src, head)), {})
        out[name] = (r.title, r.size, r.items, runtime or {}, exclusive)

    looks = function_body(story_src, "static void LooksTemplate(Template &t, int y)")
    status = [("%s. Speed: %s. A time skip is under way.", (state, speed)) for state in ("Running", "Paused")
              for speed in ("normal", "custom", "slow")] + \
             [("%s. Speed: %s. A time warp is under way.", (state, "custom")) for state in ("Running", "Paused")]
    warp = [("Time Warp: +3 years (%s)", (shown,)) for shown in (PRICE, "unavailable", "free")]
    skip = [("Choose Time Skip Amount (%s)...", (shown,)) for shown in (PRICE, "unavailable")] + \
           [("Choose Time Skip Amount (free)...", ())]
    build("time-controls", time_src, "static void ShowTimeControls(HWND owner)",
          given={"warpLabel": "", "skipLabel": ""},
          runtime={"ID_TC_STATUS": status, "ID_TC_WARP": warp, "ID_TC_SKIP": skip})
    skip_note = ("The family moves forward one Time Warp at a time (up to 3 years each), and the game runs normally "
                 "after each: birthdays, babies, leaving home and old age all happen as after a Time Warp. %s Keep the "
                 "game running (not paused) until it is done.")
    build("time-skip-amount", time_src, "static int AskSkipYears(HWND owner)",
          runtime={"ID_TS_NOTE": [(skip_note, (f"It costs {PRICE} once, the Time Warp's price.",)),
                                  (skip_note, ("It is free: Free and Guaranteed Cheats is on.",))]})
    story_rows = {
        "ID_ST_REVIVE": [("Revive a Family Member (%s)...", (PRICE,)), ("Revive a Family Member (free)...", ())],
        "ID_ST_PICK": [("Pick an Event (%s)...", (PRICE,)), ("Pick an Event (free)...", ())],
        "ID_ST_CUSTOM": [("Custom Events (%s)...", (PRICE,)), ("Custom Events (free)...", ())],
        "ID_ST_SEXNOW": [("%s %s", ("Sex:", "Female")), ("%s %s", ("Sex:", "Male"))],
    }
    build("story-cheat-upgrades", story_src, "static Template &StoryTemplate()", runtime=story_rows,
          functions={"LooksTemplate": ([None, "y"], looks)})
    names = owned_names()
    build("owned-upgrades", story_src, "static Template &OwnedUpgradesTemplate()",
          given={"kOwnedCount": len(names)},
          runtime={f"ID_OU_FIRST + {i}": [(n, ())] for i, n in enumerate(names)})
    build("details-upgrades", up_src, "static int ShowUpgrades(HWND owner)",
          given={"price": [PRICE] * 4, "skipLabel": "", "skipPrice": 0},
          runtime={"ROW_TIME_SKIP": skip + [("Choose Time Skip Amount...", ())],
                   "ID_UP_SKIP_NOTE": [("Needs the Time Controls patch.", ()),
                                       ("The whole family moves forward 1 to 72 years, one Time Warp at a time.", ())]})
    build("change-appearance", up_src, "static void ShowChooser(HWND owner, int slot)",
          given={"caption": "Change Appearance: Bartholomew Fitzgerald-Montgomery"},
          runtime={"ID_CA_BODY_TEXT": [("Body %s (Holiday)", ("999",))],
                   "ID_CA_HEAD_TEXT": [("Head %s (old)", ("999",))],
                   "ID_CA_PRICE_NOTE": [("OK pays %s when the head, body or head look changes. The sex, gender "
                                         "presentation and skin tone are free. Cancel changes nothing.", (PRICE,))]})
    build("change-appearance-for-all", up_src, "static void ShowAllChooser(HWND owner)",
          runtime={"ID_ALL_PRICE": [("OK charges %s. Cancel changes nothing.", (PRICE,))]})
    counter = lambda limit: [("%d / %s characters - too long", (str(limit + 1), f"{limit:,}"))]
    build("custom-event-popup", ce_src, "static Template &CustomEventPopupTemplate()",
          runtime={f"ID_CE_CHOICE1 + {k}": [("W" * 30, ())] for k in range(4)},
          exclusive=[({"ID_CE_CHOICE1 + 0", "ID_CE_CHOICE1 + 1", "ID_CE_CHOICE1 + 2", "ID_CE_CHOICE1 + 3"},
                      {"IDOK"})])
    build("custom-events", ce_src, "static Template &CustomEventsTemplate()",
          runtime={"ID_CE_NOTE": [("Events from the patcher's Custom Events folder, and events written here (kept "
                                   "on this computer; only those can be edited or deleted here). The picked one pops "
                                   "up in the game once the store is closed. Cancel plays none.", ())]})
    build("custom-event-editor", ce_src, "static Template &CeEditorTemplate()",
          runtime={"ID_WR_TITLE_COUNT": counter(60), "ID_WR_TEXT_COUNT": counter(20000)})
    build("custom-event-text", ce_src, "static Template &CeTextTemplate(const wchar_t *caption)",
          given={"caption": "Not in This Game"})
    build("custom-events-effect", ce_src, "static Template &CeEffectTemplate()")
    build("custom-events-outcome", ce_src, "static Template &CeOutcomeTemplate()",
          runtime={"ID_OC_RESULT_COUNT": counter(20000)})
    build("custom-events-answer", ce_src, "static Template &CeAnswerTemplate()",
          runtime={"ID_AN_LABEL_COUNT": counter(60)})
    build("custom-events-writer", ce_src, "static Template &CeWriterTemplate()",
          runtime={"ID_WR_TITLE_COUNT": counter(60), "ID_WR_TEXT_COUNT": counter(20000)})
    french_pick = {}
    for row in french_rows():
        for note in ("eString_PickEventTitle", "eString_PickEventQuestion", "eString_PickEventButton",
                     "eString_PickEventCancel", "eString_PickEventOverrideBox"):
            if row[3].split(";")[0].strip() == note:
                french_pick[note] = row[1]
    build("pick-an-event", pick_src, "static bool VF2PickBuildTemplate(", item="VF2PickTemplateItem", begin=None,
          given={"prompt": french_pick.get("eString_PickEventQuestion", ""),
                 "pick": french_pick.get("eString_PickEventButton", ""),
                 "cancel": french_pick.get("eString_PickEventCancel", ""), "none": "",
                 "overrideText": french_pick.get("eString_PickEventOverrideBox", ""),
                 "kVF2PickIdList": 1001, "kVF2PickIdNote": 1002, "kVF2PickIdOverride": 1003,
                 "kVF2PickIdPrompt": 1004})
    t, _, items, rt, ex = out["pick-an-event"]
    consts = Constants([pick_src])
    out["pick-an-event"] = (french_pick.get("eString_PickEventTitle"),
                            (consts.get("kVF2PickDialogWidth"), consts.get("kVF2PickDialogHeight")), items, rt, ex)
    return out


_FR = None


def french_rows() -> list[list[str]]:
    rows = []
    for line in FRENCH.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith(("#", "@", "Key\t")):
            continue
        parts = line.split("\t")
        if len(parts) >= 3:
            rows.append(parts + [""] * (4 - len(parts)))
    return rows


def french() -> dict:
    global _FR
    if _FR is None:
        _FR = {}
        for row in french_rows():
            if row[2] and (row[1] not in _FR or len(row[2]) > len(_FR[row[1]])):
                _FR[row[1]] = row[2]
    return _FR


def words(fmt: str, args, lang: str) -> str:
    tr = (lambda s: french().get(s, s)) if lang == "fr" else (lambda s: s)
    out = tr(fmt)
    for a in args:
        out = re.sub(r"%[sd]", lambda _m, a=a: tr(a), out, count=1)
    return out


DIALOGS = dialogs()
NAMES = sorted(DIALOGS)


def test_every_dialog_is_found():
    """Each Win32 dialog the DLLs and Pick an Event build is read, with all its controls."""
    counts = {name: len(DIALOGS[name][2]) for name in NAMES}
    assert counts == {"change-appearance": 26, "change-appearance-for-all": 49, "custom-event-editor": 20,
                      "custom-event-popup": 6, "custom-event-text": 2, "custom-events": 9,
                      "custom-events-answer": 11, "custom-events-effect": 13, "custom-events-outcome": 13,
                      "custom-events-writer": 14, "details-upgrades": 41, "owned-upgrades": 23, "pick-an-event": 6,
                      "story-cheat-upgrades": 26, "time-controls": 11, "time-skip-amount": 6}, counts
    for name in NAMES:
        _, size, items, runtime, _ = DIALOGS[name]
        assert all(isinstance(v, int) for v in size), name
        for it in items:
            assert all(isinstance(it[k], int) for k in ("cls", "style", "x", "y", "w", "h")), (name, it)
        known = set(_keys(items))
        for key in runtime:
            assert key in known, (name, key)


# Loops place rows: name each control by its id expression with the loop's number in it.
def _keys(items) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for it in items:
        base = it["id_name"]
        if re.search(r"\+\s*[a-z]\b", base):
            first = base.split("+")[0].strip()
            k = seen.get(first, 0)
            seen[first] = k + 1
            out.append(f"{first} + {k}")
        else:
            out.append(base)
    return out


def _kind(it) -> str:
    cls, low = it["cls"], it["style"] & 0xF
    if cls == BUTTON:
        return {0: "push", 1: "push", 7: "group", 0xB: "owner"}.get(low, "check")
    if cls == STATIC:
        low = it["style"] & 0x1F
        return "owner" if low == 0xD else "icon" if low == 0x3 else "static"      # SS_OWNERDRAW, SS_ICON
    return {EDIT: "edit", LISTBOX: "list", COMBOBOX: "combo"}.get(cls, "other")


def overlaps(boxes, kinds, keys, exclusive, caption):
    """Pairs of boxes (x, y, w, h) that intersect: a group box may hold controls wholly inside it, under its caption;
    VV's checkmark badge sits on its upgrade row's picture (two icons: vv2_origins_icons.rc dialog 212)."""
    bad = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            apart = a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]
            if apart or (kinds[i] == "icon" and kinds[j] == "icon"):
                continue
            if any((keys[i] in s1 and keys[j] in s2) or (keys[j] in s1 and keys[i] in s2) for s1, s2 in exclusive):
                continue
            pair = [(i, j), (j, i)]
            ok = False
            for g, c in pair:
                if kinds[g] == "group" and kinds[c] != "group":
                    G, C = boxes[g], boxes[c]
                    ok = (C[0] >= G[0] + 1 and C[0] + C[2] <= G[0] + G[2] - 1 and C[1] >= G[1] + caption
                          and C[1] + C[3] <= G[1] + G[3] - 1)
            if not ok:
                bad.append((keys[i], keys[j]))
    return bad


@pytest.mark.parametrize("name", NAMES)
def test_template_controls_are_apart_and_inside(name):
    """In dialog units: every control inside the window, none on top of another (a group box's own controls inside
    it, under its caption, 8 units)."""
    _, (w, h), items, _, exclusive = DIALOGS[name]
    keys = _keys(items)
    kinds = [_kind(it) for it in items]
    # a drop-down list's template height is its open list: closed it is one line (12 units at most)
    boxes = [(it["x"], it["y"], it["w"], min(it["h"], 12) if it["cls"] == COMBOBOX else it["h"]) for it in items]
    outside = [k for k, b in zip(keys, boxes) if b[0] < 0 or b[1] < 0 or b[0] + b[2] > w or b[1] + b[3] > h]
    assert not outside, f"{name}: outside the {w} x {h} window: {outside}"
    bad = overlaps(boxes, kinds, keys, exclusive, 8)
    assert not bad, f"{name}: controls on top of each other: {bad}"


def test_the_custom_event_popups_close_and_choices_are_never_shown_together():
    """The popup's Close sits where its third and fourth choice buttons are; its WM_INITDIALOG shows one or the
    other, never both (the exception the overlap checks allow)."""
    ce = _src("b200customevents", "b200customevents.cpp")
    proc = function_body(ce, "static INT_PTR CALLBACK CePopupProc(")
    assert "if (labelled && k < choices) SetWindowTextW(b, p->page->choices[k].label);\n            else ShowWindow(b, SW_HIDE);" in proc
    assert "ShowWindow(GetDlgItem(dlg, IDOK), labelled ? SW_HIDE : SW_SHOW);" in proc


# ----------------------------------------------------------------------------------------- built for real
if os.name == "nt":
    import ctypes
    from ctypes import wintypes as W

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    LRESULT = ctypes.c_ssize_t
    DLGPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
    user32.CreateDialogIndirectParamW.restype = W.HWND
    user32.CreateDialogIndirectParamW.argtypes = [W.HINSTANCE, ctypes.c_void_p, W.HWND, DLGPROC, W.LPARAM]
    user32.GetDlgItem.restype = W.HWND
    user32.GetDlgItem.argtypes = [W.HWND, ctypes.c_int]
    user32.SendMessageW.restype = LRESULT
    user32.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
    user32.GetWindow.restype = W.HWND
    user32.GetWindow.argtypes = [W.HWND, W.UINT]
    user32.GetDC.restype = W.HDC
    user32.GetDC.argtypes = [W.HWND]
    user32.ReleaseDC.argtypes = [W.HWND, W.HDC]
    user32.DrawTextW.argtypes = [W.HDC, W.LPCWSTR, ctypes.c_int, ctypes.POINTER(W.RECT), W.UINT]
    user32.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
    user32.GetClientRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
    user32.MapWindowPoints.argtypes = [W.HWND, W.HWND, ctypes.POINTER(W.RECT), W.UINT]
    user32.SetWindowTextW.argtypes = [W.HWND, W.LPCWSTR]
    user32.GetWindowLongW.argtypes = [W.HWND, ctypes.c_int]
    user32.GetDlgCtrlID.argtypes = [W.HWND]
    user32.IsWindowVisible.argtypes = [W.HWND]
    user32.DestroyWindow.argtypes = [W.HWND]
    user32.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
    user32.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
    user32.PrintWindow.argtypes = [W.HWND, W.HDC, W.UINT]
    user32.GetWindowDC.restype = W.HDC
    user32.GetWindowDC.argtypes = [W.HWND]
    gdi32.SelectObject.restype = W.HGDIOBJ
    gdi32.SelectObject.argtypes = [W.HDC, W.HGDIOBJ]
    gdi32.CreateCompatibleDC.restype = W.HDC
    gdi32.CreateCompatibleDC.argtypes = [W.HDC]
    gdi32.CreateCompatibleBitmap.restype = W.HBITMAP
    gdi32.CreateCompatibleBitmap.argtypes = [W.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.GetDIBits.argtypes = [W.HDC, W.HBITMAP, W.UINT, W.UINT, ctypes.c_void_p, ctypes.c_void_p, W.UINT]
    gdi32.DeleteObject.argtypes = [W.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [W.HDC]
    _proc = DLGPROC(lambda h, m, w, l: 0)


def template_bytes(title, size, items, points, texts) -> bytes:
    def wstr(s):
        return (s or "").encode("utf-16-le") + b"\0\0"
    style = 0x80 | 0x40 | 0x80000000 | 0x00C00000 | 0x00080000       # DS_MODALFRAME | DS_SETFONT | popup, caption
    b = bytearray(struct.pack("<IIHhhhh", style, 0, len(items), 0, 0, size[0], size[1]))
    b += b"\0\0\0\0" + wstr(title) + struct.pack("<H", points) + wstr("Segoe UI")
    for it, text in zip(items, texts):
        while len(b) % 4:
            b += b"\0"
        ident = it["id"] if isinstance(it["id"], int) else 0xFFFF
        b += struct.pack("<IIhhhhH", (it["style"] | 0x50000000) & 0xFFFFFFFF, 0, it["x"], it["y"], it["w"], it["h"],
                         ident & 0xFFFF)
        b += struct.pack("<HH", 0xFFFF, it["cls"]) + wstr(text) + b"\0\0"
    return bytes(b)


def measure(hwnd, text, flags, width=0):
    dc = user32.GetDC(hwnd)
    font = user32.SendMessageW(hwnd, 0x31, 0, 0)                       # WM_GETFONT
    old = gdi32.SelectObject(dc, font)
    r = W.RECT(0, 0, width, 0)
    user32.DrawTextW(dc, text, -1, ctypes.byref(r), flags | 0x400)     # DT_CALCRECT
    gdi32.SelectObject(dc, old)
    user32.ReleaseDC(hwnd, dc)
    return r.right - r.left, r.bottom - r.top


def snapshot(hwnd, path: Path):
    from PIL import Image
    r = W.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    screen = user32.GetDC(None)
    mem = gdi32.CreateCompatibleDC(screen)
    bmp = gdi32.CreateCompatibleBitmap(screen, w, h)
    old = gdi32.SelectObject(mem, bmp)
    user32.PrintWindow(hwnd, mem, 0)
    info = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.c_char_p(info + b"\0" * 1024), 0)
    gdi32.SelectObject(mem, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(None, screen)
    Image.frombuffer("RGB", (w, h), buf.raw, "raw", "BGRX", 0, 1).save(path)


SCALES = {100: 9, 125: 11, 150: 14}   # Segoe UI 9 at 96 dpi; 11 and 14 points are its pixels at 120 and 144 dpi


def build_dialog(name, points, lang):
    """The dialog built by Windows, each control given its longest words; (dialog, [(key, item, hwnd, [words])])."""
    title, size, items, runtime, exclusive = DIALOGS[name]
    keys = _keys(items)
    tr = (lambda s: french().get(s, s)) if lang == "fr" else (lambda s: s)
    texts = [tr(it["text"]) if it["text"] else "" for it in items]
    if hasattr(ctypes.windll.user32, "SetThreadDpiAwarenessContext"):
        ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-1))   # 96 dpi: the points do the scaling
    dlg = user32.CreateDialogIndirectParamW(None, template_bytes(tr(title or name), size, items, points, texts),
                                            None, _proc, 0)
    assert dlg, ctypes.get_last_error()
    children = []
    child = user32.GetWindow(dlg, 5)                                    # GW_CHILD, in template order
    while child:
        children.append(child)
        child = user32.GetWindow(child, 2)                              # GW_HWNDNEXT
    assert len(children) == len(items), name
    out = []
    for key, it, hwnd, text in zip(keys, items, children, texts):
        say = [words(f, a, lang) for f, a in runtime.get(key, [])] or ([text] if text else [])
        out.append((key, it, hwnd, say))
    return dlg, out


@pytest.mark.skipif(os.name != "nt", reason="Windows builds the dialogs")
@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("scale", sorted(SCALES))
@pytest.mark.parametrize("name", NAMES)
def test_built_dialog_fits_at_every_scale(name, scale, lang):
    """Built by Windows at the scale's font size: the controls' pixel boxes apart and inside the window, and every
    label, button, tick box and group caption holds its words (the longest the code puts in)."""
    points = SCALES[scale]
    f = points / 9
    dlg, controls = build_dialog(name, points, lang)
    try:
        client = W.RECT()
        user32.GetClientRect(dlg, ctypes.byref(client))
        boxes, kinds, keys, problems = [], [], [], []
        for key, it, hwnd, say in controls:
            r = W.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            user32.MapWindowPoints(None, dlg, ctypes.byref(r), 2)
            box = (r.left, r.top, r.right - r.left, r.bottom - r.top)
            boxes.append(box)
            kinds.append(_kind(it))
            keys.append(key)
            if box[0] < 0 or box[1] < 0 or box[0] + box[2] > client.right or box[1] + box[3] > client.bottom:
                problems.append(f"{key} is cut off by the window's edge")
            kind, (w, h) = kinds[-1], box[2:]
            for text in say:
                if not text:
                    continue
                if kind == "push":
                    tw, th = measure(hwnd, text, 0x20)                  # DT_SINGLELINE
                    if tw + round(8 * f) > w or th > h:
                        problems.append(f"{key}: {text!r} needs {tw}+{round(8 * f)} x {th}, has {w} x {h}")
                elif kind == "check":
                    tw, th = measure(hwnd, text, 0x20)
                    need = tw + round(13 * f) + round(5 * f)
                    if need > w or th > h:
                        problems.append(f"{key}: {text!r} needs {need} x {th}, has {w} x {h}")
                elif kind == "group":
                    tw, th = measure(hwnd, text, 0x20)
                    if tw + round(16 * f) > w:
                        problems.append(f"{key}: caption {text!r} needs {tw}+{round(16 * f)}, has {w}")
                elif kind == "static":
                    tw, th = measure(hwnd, text, 0x10, w)               # DT_WORDBREAK, as SS_LEFT draws
                    if tw > w or th > h:
                        problems.append(f"{key}: {text!r} needs {tw} x {th}, has {w} x {h}")
        cap = max((measure(hwnd, say[0], 0x20)[1] for key, it, hwnd, say in controls
                   if _kind(it) == "group" and say), default=0)
        for i, j in overlaps(boxes, kinds, keys, DIALOGS[name][4], cap):
            problems.append(f"{i} and {j} are on top of each other")
        if SHOTS:
            for key, it, hwnd, say in controls:                       # show the longest words in the picture
                if say:
                    user32.SetWindowTextW(hwnd, max(say, key=lambda s: measure(hwnd, s, 0x20)[0]))
            user32.SetWindowPos(dlg, None, 0, 0, 0, 0, 0x1 | 0x4 | 0x10 | 0x40)   # NOSIZE|NOZORDER|NOACTIVATE|SHOW
            user32.UpdateWindow(dlg)
            folder = Path(SHOTS)
            folder.mkdir(parents=True, exist_ok=True)
            snapshot(dlg, folder / f"{name}-{scale}-{lang}.png")
        assert not problems, f"{name} at {scale}% ({lang}):\n" + "\n".join(problems)
    finally:
        user32.DestroyWindow(dlg)
