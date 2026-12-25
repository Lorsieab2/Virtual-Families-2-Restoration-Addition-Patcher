"""Both scroll bars on Pick an Event's dialog, the one Windows dialog the B200 executable makes itself (the owner,
2026-12-12: "I hope all windows that use the windows dialogs have scroll bars, horizontal and vertical too.
regardless if they need it").

The executable's code has no <windows.h> and imports nothing new, so it can't include the Virtual Villagers patcher's
header (runtime/native/shared/scroll_both.h, which the companion DLLs include byte for byte). The generator carries a
port of it instead (work/patch_mobile_furniture_pack.py, "Both scroll bars on Pick an Event's dialog": every user32
call looked up by name). Layers:

* always: the port is in the Pick an Event block, the dialog procedure attaches it at WM_INITDIALOG, every call it
  looks up is a user32 export in the table's order, and it imports nothing (no dllimport, no new placeholder);
* with Visual Studio (VF2_VCVARS32): the port, cut from the generator, and the header are built into one harness.
  Two copies of Pick an Event's template (400 x 236 at Segoe UI 9, resizable, its six controls) are made for real, one
  attached by the header and one by the port, and driven by the same messages: opening, shrinking to the smallest
  size, every bar code, the wheel, Shift + the wheel, the tilt wheel, a control given the focus by a call (no key:
  the content stays), Shift+Tab and Tab moving the focus (the keyboard: the control comes into view), a control
  hidden and a WM_COMMAND, growing again, and closing. After every step the two windows must agree on everything the
  header sets: the styles, the window and client sizes, both bars' range, page and position, whether each bar is
  grayed, every control's place, the smallest size and each message's answer. A change to either side that is not
  made to the other fails here. Then on a smaller screen (a work area made up for the header and the port alike,
  where this screen's is taller: 1040, 816, 768, 720 and 600 pixels, and the template's own edges -- 1 px shorter
  than it, shorter by exactly its bottom margin, and by 1 px more -- so the edges are checked whatever this screen
  is; the Virtual Villagers patcher's dialog_kit_harness.c checks), with the template as it is and made 120 and 400
  dialog units taller (its list and text longer; 120 opens centered below the top of a 1536 x 864 laptop's screen,
  400 is taller than most screens): a dialog taller than the work area opens as tall as it and wholly inside it,
  title bar too: with a control cut off, the vertical bar is live and its last control reachable; with only the
  empty bottom margin cut (every control in view, and the header never counts the margin as content), the bar is
  shown grayed; one that fits opens exactly as it does on this screen; and the port's window opens exactly where the
  header's does.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "work" / "patch_mobile_furniture_pack.py"
HEADER = ROOT / "runtime" / "native" / "shared" / "scroll_both.h"
VCVARS = os.environ.get("VF2_VCVARS32")
START = "// ---- Both scroll bars on Pick an Event's dialog"
END = "// ---- the end of both scroll bars"


def port() -> str:
    text = GEN.read_text(encoding="utf-8")
    return text[text.index(START):text.index(END) + len(END)]


def pick_block() -> str:
    text = GEN.read_text(encoding="utf-8")
    start = text.index("// Pick an Event (see PICK_EVENT_* in the generator;")
    return text[start:text.index("// R Refreshes the Store loader", start)]


def test_the_port_is_in_the_pick_an_event_block_and_attached_at_wm_initdialog():
    block = pick_block()
    assert block.count(START) == 1 and block.count(END) == 1
    assert block.index(END) < block.index("static int __stdcall VF2PickDialogProc(")
    proc = block[block.index("static int __stdcall VF2PickDialogProc("):]
    init = proc[proc.index("if (msg == 0x0110) {"):proc.index("if (msg == 0x0111) {")]
    lines = [line.strip() for line in init.splitlines()]
    at = next(i for i, line in enumerate(lines) if line.startswith("VF2SbAttach(dlg);"))
    assert lines[at + 1].startswith("return 1;")              # last, after the dialog placed and filled its controls


def test_every_call_is_a_user32_export_looked_up_by_name():
    code = port()
    fields = re.findall(r"\(__stdcall \*(\w+)\)\(", code[code.index("struct VF2SbWin {"):code.index("};",
                        code.index("struct VF2SbWin {"))])
    names = re.findall(r'"(\w+)"', code[code.index("static const char *const names[kVF2SbCalls]"):
                                        code.index("};", code.index("static const char *const names"))])
    assert fields == names                                     # the table's order is the struct's
    assert len(names) == int(re.search(r"kVF2SbCalls = (\d+);", code).group(1))
    assert "dllimport" not in code and not re.search(r"__[A-Z0-9_]+__", code)
    assert "'u','s','e','r','3','2','.','d','l','l'" in code
    # every Windows call the header makes (its A variants and IsWindowUnicode only choose between A and W; this
    # dialog is always Unicode)
    header = HEADER.read_text(encoding="utf-8")
    windows = {"GetPropW", "SetPropW", "RemovePropW", "GetScrollInfo", "SetScrollInfo", "ScrollWindowEx",
               "UpdateWindow", "GetWindow", "GetWindowLongW", "GetWindowRect", "MapWindowPoints", "GetClientRect",
               "GetParent", "GetSystemMetrics", "RegisterWindowMessageW", "PostMessageW", "AdjustWindowRectEx",
               "MonitorFromWindow", "GetMonitorInfoW", "SetWindowPos", "ShowScrollBar", "IsWindow",
               "CallWindowProcW", "DefWindowProcW", "SetWindowLongW", "GetAncestor", "IsChild", "GetKeyboardState"}
    assert windows == set(names)
    for call in windows - {"SetWindowLongW", "GetWindowLongW"}:
        assert re.search(r"\b" + call + r"\(", header), call
    assert "SetWindowLongPtrW" in header and "GetWindowLongW" in header   # 32-bit: the Ptr forms are these


HARNESS = r'''
#include <windows.h>
#include <stdio.h>
// A smaller screen, made up: while gWorkHeight is not 0, the header and the port (whose GetMonitorInfoW, looked up by
// name, is this one) see the monitor's work area cut to that height, so every PC checks how a dialog taller than it
// opens.
static int gWorkHeight;
static BOOL WINAPI WorkInfo(HMONITOR monitor, LPMONITORINFO info) {
    BOOL ok = GetMonitorInfoW(monitor, info);
    if (ok && gWorkHeight > 0) info->rcWork.bottom = info->rcWork.top + gWorkHeight;
    return ok;
}
#define GetMonitorInfoW WorkInfo
#include "@HEADER@"
#undef GetMonitorInfoW

static HMODULE __stdcall SbLoadLibraryW(const unsigned short *name) { return LoadLibraryW((const wchar_t *)name); }
static void *__stdcall SbGetProcAddress(void *module, const char *name) {
    if (lstrcmpA(name, "GetMonitorInfoW") == 0) return (void *)&WorkInfo;
    return (void *)GetProcAddress((HMODULE)module, name);
}
#define LoadLibraryW(n) SbLoadLibraryW(n)
#define GetProcAddress(m, n) SbGetProcAddress(m, n)
@PORT@
#undef LoadLibraryW
#undef GetProcAddress

// Pick an Event's template (VF2PickBuildTemplate's styles, sizes and controls)
static WORD gTemplate[1024];
static int gWords;
static void W(unsigned v) { gTemplate[gWords++] = (WORD)v; }
static void L(DWORD v) { W(v & 0xFFFF); W(v >> 16); }
static void T(const wchar_t *s) { while (*s) W(*s++); W(0); }
static void Item(unsigned atom, DWORD style, int x, int y, int cx, int cy, int id, const wchar_t *text) {
    ++gTemplate[4];
    if (gWords % 2) W(0);
    L(style | WS_CHILD | WS_VISIBLE); L(0); W(x); W(y); W(cx); W(cy); W(id & 0xFFFF); W(0xFFFF); W(atom); T(text); W(0);
}
// `taller`: dialog units added to the height, the list and the text that much longer (0: the template itself)
static void Build(int taller = 0) {
    gWords = 0;
    L(DS_SETFONT | DS_CENTER | WS_POPUP | WS_CAPTION | WS_SYSMENU | WS_THICKFRAME | WS_MAXIMIZEBOX); L(0); W(0); W(0);
    W(0); W(400); W(236 + taller); W(0); W(0); T(L"Pick an Event"); W(9); T(L"Segoe UI");
    Item(0x82, 0, 8, 6, 232, 10, 3004, L"Choose the event that will happen next:");
    Item(0x83, LBS_NOTIFY | LBS_NOINTEGRALHEIGHT | WS_VSCROLL | WS_HSCROLL | WS_BORDER | WS_TABSTOP, 8, 18, 232,
         176 + taller, 3001, L"");
    Item(0x81, ES_MULTILINE | ES_AUTOVSCROLL | ES_READONLY | WS_VSCROLL, 248, 18, 144, 176 + taller, 3002, L"");
    Item(0x80, BS_AUTOCHECKBOX | WS_TABSTOP, 8, 198 + taller, 384, 12, 3003, L"Override");
    Item(0x80, BS_DEFPUSHBUTTON | WS_TABSTOP, 212, 214 + taller, 96, 16, IDOK, L"Pick This Event");
    Item(0x80, BS_PUSHBUTTON | WS_TABSTOP, 312, 214 + taller, 80, 16, IDCANCEL, L"Cancel");
}

static INT_PTR CALLBACK ByHeader(HWND d, UINT m, WPARAM, LPARAM) {
    if (m == WM_INITDIALOG) { scroll_both_attach(d); return TRUE; }
    return FALSE;
}
static INT_PTR CALLBACK ByPort(HWND d, UINT m, WPARAM, LPARAM) {
    if (m == WM_INITDIALOG) { VF2SbAttach(d); return TRUE; }
    return FALSE;
}
static void Pump() {
    MSG m;
    while (PeekMessageW(&m, 0, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessageW(&m); }
}

struct Snap { LONG style, ex; int w, h, cw, ch; SCROLLINFO s[2]; DWORD state[2]; RECT kid[8]; int kids;
              POINT minTrack; HWND focus; };
static void Take(HWND d, Snap &s) {
    ZeroMemory(&s, sizeof s);
    s.style = GetWindowLongW(d, GWL_STYLE); s.ex = GetWindowLongW(d, GWL_EXSTYLE);
    RECT r; GetWindowRect(d, &r); s.w = r.right - r.left; s.h = r.bottom - r.top;
    GetClientRect(d, &r); s.cw = r.right; s.ch = r.bottom;
    for (int b = 0; b < 2; ++b) {
        s.s[b].cbSize = sizeof(SCROLLINFO); s.s[b].fMask = SIF_RANGE | SIF_PAGE | SIF_POS;
        GetScrollInfo(d, b == 0 ? SB_HORZ : SB_VERT, &s.s[b]);
        SCROLLBARINFO i = { sizeof i };
        GetScrollBarInfo(d, b == 0 ? OBJID_HSCROLL : OBJID_VSCROLL, &i);
        s.state[b] = i.rgstate[0];
    }
    for (HWND c = GetWindow(d, GW_CHILD); c && s.kids < 8; c = GetWindow(c, GW_HWNDNEXT)) {
        GetWindowRect(c, &s.kid[s.kids]); MapWindowPoints(0, d, (POINT *)&s.kid[s.kids], 2); ++s.kids;
    }
    MINMAXINFO m; ZeroMemory(&m, sizeof m);
    SendMessageW(d, WM_GETMINMAXINFO, 0, (LPARAM)&m);
    s.minTrack = m.ptMinTrackSize;
    HWND f = GetFocus();
    s.focus = f && GetParent(f) == d ? (HWND)(INT_PTR)GetDlgCtrlID(f) : 0;
}
static int gFail, gSteps;
static void Same(const char *step, HWND a, HWND b) {
    Snap x, y; Take(a, x); Take(b, y); ++gSteps;
    bool ok = x.style == y.style && x.ex == y.ex && x.w == y.w && x.h == y.h && x.cw == y.cw && x.ch == y.ch
        && x.kids == y.kids && x.minTrack.x == y.minTrack.x && x.minTrack.y == y.minTrack.y;
    for (int k = 0; k < 2; ++k)
        ok = ok && x.s[k].nMin == y.s[k].nMin && x.s[k].nMax == y.s[k].nMax && x.s[k].nPage == y.s[k].nPage
             && x.s[k].nPos == y.s[k].nPos && x.state[k] == y.state[k];
    for (int k = 0; k < x.kids; ++k) ok = ok && EqualRect(&x.kid[k], &y.kid[k]);
    printf("%s %s: %dx%d client %dx%d h %d/%d/%u@%d v %d/%d/%u@%d | port %dx%d client %dx%d h %d/%d/%u@%d v %d/%d/%u@%d\n",
           ok ? "same" : "DIFFERENT", step, x.w, x.h, x.cw, x.ch, x.s[0].nMin, x.s[0].nMax, x.s[0].nPage, x.s[0].nPos,
           x.s[1].nMin, x.s[1].nMax, x.s[1].nPage, x.s[1].nPos, y.w, y.h, y.cw, y.ch, y.s[0].nMin, y.s[0].nMax,
           y.s[0].nPage, y.s[0].nPos, y.s[1].nMin, y.s[1].nMax, y.s[1].nPage, y.s[1].nPos);
    if (!ok) ++gFail;
}
static void Both(const char *step, HWND a, HWND b, UINT m, WPARAM wp, LPARAM lp) {
    LRESULT x = SendMessageW(a, m, wp, lp), y = SendMessageW(b, m, wp, lp);
    Pump();
    if (x != y) { printf("DIFFERENT answer %s: %ld vs %ld\n", step, (long)x, (long)y); ++gFail; }
    Same(step, a, b);
}

// the shown control farthest right and down
static HWND LastControl(HWND d) {
    HWND best = 0;
    LONG edge = -1;
    for (HWND c = GetWindow(d, GW_CHILD); c; c = GetWindow(c, GW_HWNDNEXT)) {
        if (!(GetWindowLongW(c, GWL_STYLE) & WS_VISIBLE)) continue;
        RECT r; GetWindowRect(c, &r);
        if (r.right + r.bottom > edge) { edge = r.right + r.bottom; best = c; }
    }
    return best;
}
// How far down the deepest shown control reaches, in client pixels (the content at its origin)
static LONG Deepest(HWND d) {
    LONG deepest = 0;
    for (HWND c = GetWindow(d, GW_CHILD); c; c = GetWindow(c, GW_HWNDNEXT)) {
        if (!(GetWindowLongW(c, GWL_STYLE) & WS_VISIBLE)) continue;
        RECT r; GetWindowRect(c, &r); MapWindowPoints(0, d, (POINT *)&r, 2);
        if (r.bottom > deepest) deepest = r.bottom;
    }
    return deepest;
}
// The template (made `taller`) attached by the header on a smaller screen (a work area `height` px tall, made up):
// one taller than that opens as tall as the work area and wholly inside it (its title bar too). With a control cut
// off, the vertical bar is live and the last control reachable; with only the template's empty bottom margin cut
// (every control in view: the header never counts the margin as content), the bar is shown grayed. One that fits
// opens exactly as it does on this screen.
static int gSmall;
static void SmallScreen(int taller, int height) {
    Build(taller);
    HWND d = CreateDialogIndirectParamW(GetModuleHandleW(0), (DLGTEMPLATE *)gTemplate, 0, ByHeader, 0);
    if (!d) { printf("FAILED: no dialog %d units taller\n", taller); ++gFail; return; }
    RECT full; GetWindowRect(d, &full);
    DestroyWindow(d);
    gWorkHeight = height;
    d = CreateDialogIndirectParamW(GetModuleHandleW(0), (DLGTEMPLATE *)gTemplate, 0, ByHeader, 0);
    MONITORINFO mi = { sizeof mi };
    if (d) WorkInfo(MonitorFromWindow(d, MONITOR_DEFAULTTONEAREST), &mi);
    gWorkHeight = 0;
    if (!d) { printf("FAILED: no dialog %d units taller, work area %d px tall\n", taller, height); ++gFail; return; }
    ++gSmall;
    Pump();
    RECT now; GetWindowRect(d, &now);
    LONG fullH = full.bottom - full.top, wantH = fullH < height ? fullH : height;
    bool ok = now.bottom - now.top == wantH;
    if (!ok) printf("FAILED %d units taller, work area %d px tall: opens %ld px tall, want %ld\n", taller, height,
                    now.bottom - now.top, wantH);
    if (fullH <= height) {
        if (!EqualRect(&now, &full)) {
            printf("FAILED %d units taller, work area %d px tall: it fits, yet it moved or changed size\n", taller,
                   height);
            ok = false;
        }
    } else {
        if (now.left < mi.rcWork.left || now.top < mi.rcWork.top || now.right > mi.rcWork.right
            || now.bottom > mi.rcWork.bottom) {
            printf("FAILED %d units taller, work area %d px tall: window (%ld,%ld,%ld,%ld) not inside the work area "
                   "(%ld,%ld,%ld,%ld)\n", taller, height, now.left, now.top, now.right, now.bottom, mi.rcWork.left,
                   mi.rcWork.top, mi.rcWork.right, mi.rcWork.bottom);
            ok = false;
        }
        SCROLLBARINFO v = { sizeof v };
        RECT inside; GetClientRect(d, &inside);
        LONG deepest = Deepest(d);
        bool got = GetScrollBarInfo(d, OBJID_VSCROLL, &v) != 0;
        if (deepest > inside.bottom) {
            if (!got || (v.rgstate[0] & (STATE_SYSTEM_UNAVAILABLE | STATE_SYSTEM_INVISIBLE))) {
                printf("FAILED %d units taller, work area %d px tall: a control (to %ld) is cut off by the %ld px "
                       "client, yet the vertical bar is not live\n", taller, height, deepest, inside.bottom);
                ok = false;
            }
        } else if (!got || !(v.rgstate[0] & STATE_SYSTEM_UNAVAILABLE) || (v.rgstate[0] & STATE_SYSTEM_INVISIBLE)) {
            printf("FAILED %d units taller, work area %d px tall: only the margin is cut (controls to %ld, client "
                   "%ld), yet the vertical bar is not shown grayed\n", taller, height, deepest, inside.bottom);
            ok = false;
        }
        HWND last = LastControl(d);
        if (last) {
            SendMessageW(d, WM_VSCROLL, SB_BOTTOM, 0);
            Pump();
            RECT client; GetClientRect(d, &client);
            RECT end; GetWindowRect(last, &end); MapWindowPoints(0, d, (POINT *)&end, 2);
            if (end.bottom > client.bottom) {
                printf("FAILED %d units taller, work area %d px tall: scrolled to the end, control %d still cut off\n",
                       taller, height, GetDlgCtrlID(last));
                ok = false;
            }
        }
    }
    // the port, on the same smaller screen: its window exactly where the header's is
    gWorkHeight = height;
    HWND p = CreateDialogIndirectParamW(GetModuleHandleW(0), (DLGTEMPLATE *)gTemplate, 0, ByPort, 0);
    gWorkHeight = 0;
    if (!p) {
        printf("FAILED %d units taller, work area %d px tall: no dialog by the port\n", taller, height);
        ok = false;
    } else {
        Pump();
        RECT there; GetWindowRect(p, &there);
        if (!EqualRect(&there, &now)) {
            printf("FAILED %d units taller, work area %d px tall: the port opens at (%ld,%ld,%ld,%ld), the header at "
                   "(%ld,%ld,%ld,%ld)\n", taller, height, there.left, there.top, there.right, there.bottom, now.left,
                   now.top, now.right, now.bottom);
            ok = false;
        }
        DestroyWindow(p);
    }
    if (!ok) ++gFail;
    DestroyWindow(d);
    Pump();
}

// The thread's keyboard as a window reads it while it handles a message: `first` and `second` down (0: none), every
// other key up (the toggles stay). Only real input changes that state, so it is set around each key by hand.
static void Keys(int first, int second) {
    BYTE keys[256];
    GetKeyboardState(keys);
    for (int k = 0; k < 256; ++k) keys[k] &= 0x01;
    if (first) keys[first] |= 0x80;
    if (second) keys[second] |= 0x80;
    SetKeyboardState(keys);
}
// `from` given the focus by a call (no key: the content stays), then `vk` (and `held`) down while the dialog manager
// handles it as it comes from the queue, as Tab and Shift+Tab do
static void Press(HWND d, HWND from, WPARAM vk, int held) {
    SetFocus(from); Pump();
    MSG m; ZeroMemory(&m, sizeof m);
    m.hwnd = from; m.message = WM_KEYDOWN; m.wParam = vk; m.lParam = 1; m.time = GetTickCount();
    Keys((int)vk, held);
    IsDialogMessageW(d, &m);
    Keys(0, 0);
    Pump();
}

int main() {
    Build();
    HWND a = CreateDialogIndirectParamW(GetModuleHandleW(0), (DLGTEMPLATE *)gTemplate, 0, ByHeader, 0);
    HWND b = CreateDialogIndirectParamW(GetModuleHandleW(0), (DLGTEMPLATE *)gTemplate, 0, ByPort, 0);
    if (!a || !b) { printf("FAILED: no dialog\n"); return 2; }
    ShowWindow(a, SW_SHOWNOACTIVATE); ShowWindow(b, SW_SHOWNOACTIVATE); Pump();
    Same("opened", a, b);
    Snap o; Take(b, o);
    if (!(o.style & WS_HSCROLL) || !(o.style & WS_VSCROLL) || !(o.style & WS_THICKFRAME)) { printf("FAILED: styles\n"); ++gFail; }
    if (!(o.state[0] & STATE_SYSTEM_UNAVAILABLE) || !(o.state[1] & STATE_SYSTEM_UNAVAILABLE)) {
        printf("FAILED: the bars are not grayed at the opening size\n"); ++gFail;
    }
    SetWindowPos(a, 0, 0, 0, 1, 1, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
    SetWindowPos(b, 0, 0, 0, 1, 1, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
    Pump(); Same("smallest", a, b);
    Take(b, o);
    if (o.state[0] & STATE_SYSTEM_UNAVAILABLE || o.state[1] & STATE_SYSTEM_UNAVAILABLE) {
        printf("FAILED: the bars are not live at the smallest size\n"); ++gFail;
    }
    const struct { UINT m; WORD code; const char *name; } bars[] = {
        { WM_VSCROLL, SB_LINEDOWN, "v line down" }, { WM_VSCROLL, SB_PAGEDOWN, "v page down" },
        { WM_VSCROLL, SB_LINEUP, "v line up" }, { WM_VSCROLL, SB_BOTTOM, "v bottom" }, { WM_VSCROLL, SB_PAGEUP, "v page up" },
        { WM_VSCROLL, SB_TOP, "v top" }, { WM_HSCROLL, SB_LINEDOWN, "h line right" }, { WM_HSCROLL, SB_PAGEDOWN, "h page right" },
        { WM_HSCROLL, SB_BOTTOM, "h end" }, { WM_HSCROLL, SB_LINEUP, "h line left" }, { WM_HSCROLL, SB_TOP, "h start" },
        { WM_VSCROLL, SB_ENDSCROLL, "v end scroll" },
    };
    for (const auto &s : bars) Both(s.name, a, b, s.m, s.code, 0);
    Both("wheel down", a, b, WM_MOUSEWHEEL, MAKEWPARAM(0, (WORD)(short)-WHEEL_DELTA), 0);
    Both("wheel down twice", a, b, WM_MOUSEWHEEL, MAKEWPARAM(0, (WORD)(short)(-2 * WHEEL_DELTA)), 0);
    Both("wheel up a little", a, b, WM_MOUSEWHEEL, MAKEWPARAM(0, (WORD)(short)30), 0);
    Both("shift wheel down", a, b, WM_MOUSEWHEEL, MAKEWPARAM(MK_SHIFT, (WORD)(short)-WHEEL_DELTA), 0);
    Both("shift wheel up", a, b, WM_MOUSEWHEEL, MAKEWPARAM(MK_SHIFT, (WORD)(short)WHEEL_DELTA), 0);
    Both("tilt right", a, b, WM_MOUSEHWHEEL, MAKEWPARAM(0, (WORD)(short)WHEEL_DELTA), 0);
    Both("tilt left", a, b, WM_MOUSEHWHEEL, MAKEWPARAM(0, (WORD)(short)-WHEEL_DELTA), 0);
    Both("v top again", a, b, WM_VSCROLL, SB_TOP, 0);
    Both("h start again", a, b, WM_HSCROLL, SB_TOP, 0);
    // each dialog's control takes the focus and then loses it (SetFocus(0)), so both get the same messages (the
    // list's LBN_SETFOCUS and LBN_KILLFOCUS reach its window as WM_COMMAND, which refreshes the bars)
    SetFocus(GetDlgItem(a, IDCANCEL)); Pump(); SetFocus(0); Pump();
    SetFocus(GetDlgItem(b, IDCANCEL)); Pump(); SetFocus(0); Pump();
    Same("Cancel takes the focus", a, b);
    SetFocus(GetDlgItem(a, 3001)); Pump(); SetFocus(0); Pump();
    SetFocus(GetDlgItem(b, 3001)); Pump(); SetFocus(0); Pump();
    Same("the list takes the focus", a, b);
    // the keyboard moves the focus: Shift+Tab from the list round to Cancel (bottom right, out of view) and Tab from
    // Cancel round to the list bring the control into view, in both
    Take(b, o);
    int before = o.s[1].nPos;
    Press(a, GetDlgItem(a, 3001), VK_TAB, VK_SHIFT); SetFocus(0); Pump();
    Press(b, GetDlgItem(b, 3001), VK_TAB, VK_SHIFT); SetFocus(0); Pump();
    Same("Shift+Tab from the list to Cancel", a, b);
    Take(b, o);
    if (o.s[1].nPos <= before) { printf("FAILED: Shift+Tab did not bring Cancel into view\n"); ++gFail; }
    before = o.s[1].nPos;
    Press(a, GetDlgItem(a, IDCANCEL), VK_TAB, 0); SetFocus(0); Pump();
    Press(b, GetDlgItem(b, IDCANCEL), VK_TAB, 0); SetFocus(0); Pump();
    Same("Tab from Cancel to the list", a, b);
    Take(b, o);
    if (o.s[1].nPos >= before) { printf("FAILED: Tab did not bring the list into view\n"); ++gFail; }
    ShowWindow(GetDlgItem(a, IDCANCEL), SW_HIDE); ShowWindow(GetDlgItem(b, IDCANCEL), SW_HIDE);
    Both("a control hidden, WM_COMMAND", a, b, WM_COMMAND, MAKEWPARAM(0, 0), 0);
    ShowWindow(GetDlgItem(a, IDCANCEL), SW_SHOW); ShowWindow(GetDlgItem(b, IDCANCEL), SW_SHOW);
    Both("shown again, WM_COMMAND", a, b, WM_COMMAND, MAKEWPARAM(0, 0), 0);
    Both("v bottom before growing", a, b, WM_VSCROLL, SB_BOTTOM, 0);
    RECT r; GetWindowRect(a, &r);
    SetWindowPos(a, 0, 0, 0, r.right - r.left + 120, r.bottom - r.top + 90, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
    SetWindowPos(b, 0, 0, 0, r.right - r.left + 120, r.bottom - r.top + 90, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
    Pump(); Same("grown", a, b);
    SetWindowPos(a, 0, 0, 0, 2000, 2000, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
    SetWindowPos(b, 0, 0, 0, 2000, 2000, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
    Pump(); Same("larger than the content", a, b);
    Take(b, o);
    if (!(o.state[0] & STATE_SYSTEM_UNAVAILABLE) || !(o.state[1] & STATE_SYSTEM_UNAVAILABLE)) {
        printf("FAILED: the bars are not grayed when everything fits\n"); ++gFail;
    }
    ShowWindow(a, SW_MINIMIZE); ShowWindow(b, SW_MINIMIZE); Pump();
    ShowWindow(a, SW_RESTORE); ShowWindow(b, SW_RESTORE); Pump(); Same("minimized and restored", a, b);
    DestroyWindow(a); DestroyWindow(b); Pump();
    RECT work; SystemParametersInfoW(SPI_GETWORKAREA, 0, &work, 0);
    static const int kTaller[] = { 0, 120, 400 };
    for (int taller : kTaller) {
        // common screens' work areas, and the template's own edges, whatever this screen is: cut by 1 px (only the
        // margin), cut by exactly its bottom margin (every control just in view), and by 1 px more (the deepest
        // control cut off by 1 px)
        LONG fullH = 0, margin = 0;
        Build(taller);
        HWND d = CreateDialogIndirectParamW(GetModuleHandleW(0), (DLGTEMPLATE *)gTemplate, 0, ByHeader, 0);
        if (d) {
            RECT outer, c; GetWindowRect(d, &outer); GetClientRect(d, &c);
            fullH = outer.bottom - outer.top;
            margin = c.bottom - Deepest(d);
            DestroyWindow(d); Pump();
        }
        int heights[] = { 1040, 816, 768, 720, 600, (int)fullH - 1, (int)(fullH - margin), (int)(fullH - margin - 1) };
        for (int i = 0; i < (int)(sizeof heights / sizeof *heights); ++i) {
            int height = heights[i];
            bool again = false;
            for (int j = 0; j < i; ++j) again = again || heights[j] == height;
            // only smaller than this screen's own (a made-up work area can only cut one), never below the smallest
            // size the header allows
            if (!again && height >= 160 && height < work.bottom - work.top) SmallScreen(taller, height);
        }
    }
    printf("small screens: %d checks\n", gSmall);
    printf(gFail ? "FAILED %d of %d steps\n" : "ALL SAME, %d steps\n", gFail ? gFail : gSteps, gSteps);
    return gFail ? 1 : 0;
}
'''


@pytest.mark.skipif(os.name != "nt" or not VCVARS, reason="set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
def test_the_port_does_what_the_header_does_message_by_message(tmp_path):
    src = tmp_path / "pick_scroll.cpp"
    src.write_text(HARNESS.replace("@HEADER@", HEADER.as_posix()).replace("@PORT@", port()), encoding="utf-8")
    run = subprocess.run(f'"{VCVARS}" >nul && cl /nologo /EHsc /W4 /WX /wd4505 pick_scroll.cpp /Fe:pick_scroll.exe '
                         f'/link user32.lib', cwd=tmp_path, shell=True, capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    run = subprocess.run([str(tmp_path / "pick_scroll.exe")], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0 and "ALL SAME" in run.stdout, run.stdout + run.stderr
