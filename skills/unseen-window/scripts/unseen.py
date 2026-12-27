"""Start a Windows program where nobody sees it, look at its windows, use them, and close it.

    python unseen.py --shot out.png -- python app.pyw                 start it, wait until its window is drawn, save the picture, close it
    python unseen.py --steps steps.json --shot out.png -- app.exe     the same, with clicks, typing and pictures in between
    python unseen.py --list -- app.exe                                what windows it opens: title, class, size (no picture)

A .cmd is started with «cmd /c file.cmd». The answer is JSON: the windows, how long the first one took, the memory held, and «seen», which must be 0.

A step is one of: {"click": [x, y]}, {"double": [x, y]}, {"right": [x, y]}, {"type": "text"}, {"key": "enter"}, {"wait": 1.5}, {"shot": "a.png"},
{"window": "part of a title"} (the steps after it go to that window), {"size": [900, 700]}. x and y are pixels in the picture.

How: Windows can hold more than one desktop, and shows one. The program is started on a new one (CreateDesktopW), its windows are asked to draw
themselves into a picture (PrintWindow), and clicks are sent to them as messages. So the mouse, the keyboard and the window in front of the person at
the computer are not touched. The clipboard is shared with them: do not test copying this way. Only ctypes; nothing is installed."""
from __future__ import annotations

import argparse
import ctypes as C
import ctypes.wintypes as W
import json
import os
import struct
import subprocess
import sys
import threading
import time
import zlib

user, kernel, gdi, dwm = (C.WinDLL(n, use_last_error=True) for n in ("user32", "kernel32", "gdi32", "dwmapi"))
P = C.c_void_p
ALL = 0x10000000                                                      # GENERIC_ALL: every right on the desktop we make
KEYS = {"enter": 13, "tab": 9, "esc": 27, "space": 32, "back": 8, "delete": 46, "left": 37, "up": 38, "right": 39, "down": 40, "home": 36, "end": 35, "pageup": 33, "pagedown": 34,
        **{"f%d" % i: 111 + i for i in range(1, 13)}}
SEE = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)


class Startup(C.Structure):
    _fields_ = [("cb", W.DWORD), ("reserved", W.LPWSTR), ("desktop", W.LPWSTR), ("title", W.LPWSTR)] + [(n, W.DWORD) for n in ("x", "y", "w", "h", "cx", "cy", "fill", "flags")] + \
               [("show", W.WORD), ("cb2", W.WORD), ("r2", P), ("stdin", P), ("stdout", P), ("stderr", P)]


class Process(C.Structure):
    _fields_ = [("process", W.HANDLE), ("thread", W.HANDLE), ("pid", W.DWORD), ("tid", W.DWORD)]


class Limits(C.Structure):                                            # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [("t1", C.c_int64), ("t2", C.c_int64), ("flags", W.DWORD), ("a", C.c_size_t), ("b", C.c_size_t), ("n", W.DWORD), ("c", C.c_size_t), ("prio", W.DWORD), ("sched", W.DWORD),
                ("io", C.c_uint64 * 6), ("pm", C.c_size_t), ("jm", C.c_size_t), ("peak_process", C.c_size_t), ("peak_job", C.c_size_t)]


class Memory(C.Structure):                                            # PROCESS_MEMORY_COUNTERS
    _fields_ = [("cb", W.DWORD), ("faults", W.DWORD)] + [(n, C.c_size_t) for n in ("peak", "now", "a", "b", "c", "d", "pagefile", "peak_pagefile")]


def _says(f, result, *args):
    f.restype, f.argtypes = result, args


_says(user.CreateDesktopW, P, W.LPCWSTR, P, P, W.DWORD, W.DWORD, P)
_says(user.SetThreadDesktop, W.BOOL, P)
_says(user.CloseDesktop, W.BOOL, P)
_says(user.EnumDesktopWindows, W.BOOL, P, SEE, W.LPARAM)
_says(user.PrintWindow, W.BOOL, W.HWND, W.HDC, W.UINT)
_says(user.GetWindowDC, W.HDC, W.HWND)
_says(user.ReleaseDC, C.c_int, W.HWND, W.HDC)
_says(user.PostMessageW, W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
_says(user.ChildWindowFromPointEx, W.HWND, W.HWND, W.POINT, W.UINT)
_says(user.SendMessageTimeoutW, C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, P)
_says(user.GetForegroundWindow, W.HWND)
_says(user.GetWindowThreadProcessId, W.DWORD, W.HWND, P)
_says(user.AttachThreadInput, W.BOOL, W.DWORD, W.DWORD, W.BOOL)
_says(user.SetFocus, W.HWND, W.HWND)
_says(user.GetFocus, W.HWND)
_says(user.SetActiveWindow, W.HWND, W.HWND)
_says(user.SetThreadDpiAwarenessContext, P, P)
_says(user.GetWindowDpiAwarenessContext, P, W.HWND)
_says(dwm.DwmGetWindowAttribute, C.c_long, W.HWND, W.DWORD, P, W.DWORD)
_says(kernel.CreateJobObjectW, W.HANDLE, P, W.LPCWSTR)
_says(kernel.SetInformationJobObject, W.BOOL, W.HANDLE, C.c_int, P, W.DWORD)
_says(kernel.QueryInformationJobObject, W.BOOL, W.HANDLE, C.c_int, P, W.DWORD, P)
_says(kernel.AssignProcessToJobObject, W.BOOL, W.HANDLE, W.HANDLE)
_says(kernel.CreateProcessW, W.BOOL, W.LPCWSTR, W.LPWSTR, P, P, W.BOOL, W.DWORD, P, W.LPCWSTR, P, P)
_says(kernel.TerminateJobObject, W.BOOL, W.HANDLE, W.UINT)
_says(kernel.WaitForSingleObject, W.DWORD, W.HANDLE, W.DWORD)
_says(kernel.ResumeThread, W.DWORD, W.HANDLE)
_says(kernel.CloseHandle, W.BOOL, W.HANDLE)
_says(kernel.OpenProcess, W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
_says(kernel.K32GetProcessMemoryInfo, W.BOOL, W.HANDLE, P, W.DWORD)
_says(kernel.GetExitCodeProcess, W.BOOL, W.HANDLE, P)
_says(gdi.CreateCompatibleDC, W.HDC, W.HDC)
_says(gdi.CreateCompatibleBitmap, P, W.HDC, C.c_int, C.c_int)
_says(gdi.SelectObject, P, W.HDC, P)
_says(gdi.GetDIBits, C.c_int, W.HDC, P, W.UINT, W.UINT, P, P, W.UINT)
_says(gdi.DeleteObject, W.BOOL, P)
_says(gdi.DeleteDC, W.BOOL, W.HDC)


def _must(ok, what: str):
    if not ok:
        raise OSError("%s: %s" % (what, C.WinError(C.get_last_error())))
    return ok


class Window:
    """One window on the hidden desktop."""

    def __init__(self, hwnd: int):
        self.hwnd = hwnd
        t, c, pid = C.create_unicode_buffer(300), C.create_unicode_buffer(120), W.DWORD()
        user.GetWindowTextW(W.HWND(hwnd), t, 300)
        user.GetClassNameW(W.HWND(hwnd), c, 120)
        self.thread = user.GetWindowThreadProcessId(hwnd, C.byref(pid))
        self.title, self.cls, self.pid = t.value, c.value, pid.value
        real, whole, r = W.RECT(), W.RECT(), W.RECT()
        user.SetThreadDpiAwarenessContext(P(-4))                      # in the pixels of the screen
        user.GetWindowRect(W.HWND(hwnd), C.byref(real))
        edge = dwm.DwmGetWindowAttribute(hwnd, 9, C.byref(r), C.sizeof(r)) == 0 and r.right > r.left      # 9: without the invisible edge by which it is resized
        self.dpi = user.GetWindowDpiAwarenessContext(hwnd)
        self.own_pixels()                                             # and in its own: a program that knows nothing of a screen at 150 % draws itself smaller
        user.GetWindowRect(W.HWND(hwnd), C.byref(whole))
        w, h = whole.right - whole.left, whole.bottom - whole.top
        k = w / max(1, real.right - real.left)
        left, top, right, low = ([round(k * v) for v in (r.left - real.left, r.top - real.top, real.right - r.right, real.bottom - r.bottom)] if edge else (0, 0, 0, 0))
        self.whole = (w, h, max(0, left), max(0, top))
        self.x, self.y, self.w, self.h = whole.left + self.whole[2], whole.top + self.whole[3], w - self.whole[2] - max(0, right), h - self.whole[3] - max(0, low)

    def own_pixels(self) -> None:
        """From here on this thread counts as the window does."""
        user.SetThreadDpiAwarenessContext(self.dpi)

    def pixels(self) -> bytes:
        """The window as it draws itself: rows of B, G, R, x from the top."""
        self.own_pixels()
        w, h, left, top = self.whole
        dc = user.GetWindowDC(self.hwnd)
        mem = gdi.CreateCompatibleDC(dc)
        bmp = gdi.CreateCompatibleBitmap(dc, w, h)
        old = gdi.SelectObject(mem, bmp)
        user.PrintWindow(self.hwnd, mem, 2)                           # 2: also what is drawn by the graphics card
        gdi.SelectObject(mem, old)
        info, data = C.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0), 64), C.create_string_buffer(w * h * 4)
        gdi.GetDIBits(mem, bmp, 0, h, data, info, 0)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(mem)
        user.ReleaseDC(self.hwnd, dc)
        raw = data.raw
        return raw if (w, h) == (self.w, self.h) else b"".join(raw[4 * (w * y + left):4 * (w * y + left + self.w)] for y in range(top, top + self.h))

    def save(self, path: str) -> None:
        with open(path, "wb") as f:
            f.write(png(self.pixels(), self.w, self.h))

    def post(self, message: int, w: int = 0, l: int = 0) -> None:
        user.PostMessageW(self.hwnd, message, w, l)

    def click(self, x: int, y: int, button: str = "click") -> None:
        """To the innermost child under the point, as Windows itself would."""
        self.own_pixels()
        at, hwnd = W.POINT(self.x + x, self.y + y), self.hwnd
        while True:
            p = W.POINT(at.x, at.y)
            user.ScreenToClient(W.HWND(hwnd), C.byref(p))
            child = user.ChildWindowFromPointEx(hwnd, p, 1)           # 1: not the invisible ones
            if not child or child == hwnd:
                break
            hwnd = child
        where = (p.y & 0xFFFF) << 16 | p.x & 0xFFFF
        down, up, held = (0x204, 0x205, 2) if button == "right" else (0x201, 0x202, 1)
        self.send(hwnd, 0x200, 0, where)
        self.send(hwnd, 0x21, self.hwnd, down << 16 | 1)              # WM_MOUSEACTIVATE: it takes the focus as it would from a hand
        for message in (down, up) + ((0x203, up) if button == "double" else ()):
            self.send(hwnd, message, 0 if message == up else held, where, held if message != up else 0)

    def write(self, text: str) -> None:
        for ch in text:
            self.send(None, 0x102, ord(ch), 1)

    def key(self, name: str) -> None:
        code = KEYS.get(name.lower()) or ord(name.upper()[0])
        self.send(None, 0x100, code, 1, code)
        self.send(None, 0x101, code, 0xC0000001)

    def send(self, hwnd: int | None, message: int, w: int, l: int, held: int = 0) -> None:
        """One message, while the program believes that the button or the key «held» is down (many ask Windows for it, and not the message).
        hwnd None: to the one that has the focus."""
        me = kernel.GetCurrentThreadId()
        joined = user.AttachThreadInput(me, self.thread, True)
        try:
            if joined and user.GetFocus() is None:
                user.SetActiveWindow(self.hwnd)
                user.SetFocus(self.hwnd)
            state = (C.c_ubyte * 256)()
            if held:
                state[held] = 0x80
            user.SetKeyboardState(state)
            user.SendMessageTimeoutW(hwnd or (user.GetFocus() if joined else None) or self.hwnd, message, w, l, 2, 2000, None)       # 2: do not wait for one that hangs
        finally:
            if joined:
                user.AttachThreadInput(me, self.thread, False)


def png(bgrx: bytes, w: int, h: int) -> bytes:
    rgb = bytearray(w * h * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgrx[2::4], bgrx[1::4], bgrx[0::4]
    rows = b"".join(b"\0" + rgb[i * w * 3:(i + 1) * w * 3] for i in range(h))
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows, 6)) + part(b"IEND", b"")


class Unseen:
    """with Unseen(["python", "app.pyw"]) as u:  u.wait(); u.window().save("a.png")"""

    def __init__(self, command: list[str], cwd: str | None = None, env: dict | None = None):
        self.command, self.cwd, self.env, self.name = command, cwd, env, "unseen-%d-%d" % (os.getpid(), time.monotonic_ns() % 10 ** 6)

    def __enter__(self):
        self.desk = _must(user.CreateDesktopW(self.name, None, None, 0, ALL, None), "CreateDesktop")
        _must(user.SetThreadDesktop(self.desk), "SetThreadDesktop (this thread already has a window: call from a new thread)")
        self.job = kernel.CreateJobObjectW(None, None)                # whatever it starts ends with it
        kernel.SetInformationJobObject(self.job, 9, C.byref(Limits(flags=0x2000)), C.sizeof(Limits))
        s, self.p = Startup(cb=C.sizeof(Startup), desktop=self.name), Process()
        env = C.create_unicode_buffer("".join("%s=%s\0" % q for q in {**os.environ, **self.env}.items()) + "\0") if self.env else None
        line = C.create_unicode_buffer(subprocess.list2cmdline(self.command))
        started = kernel.CreateProcessW(None, line, None, None, False, 0x4 | 0x400 | 0x4000 | 0x08000000, env, self.cwd, C.byref(s), C.byref(self.p))
        if not started:
            error = C.get_last_error()
            self.__exit__()
            raise OSError("cannot start %s: %s" % (self.command[0], C.WinError(error)))
        kernel.AssignProcessToJobObject(self.job, self.p.process)
        kernel.ResumeThread(self.p.thread)
        self.began = time.perf_counter()
        return self

    def __exit__(self, *_):
        if self.p.process:
            self.memory = self.held()
            for w in self.windows():
                w.post(0x10)                                          # WM_CLOSE: let it end by itself, and save what it saves
            kernel.WaitForSingleObject(self.p.process, 3000)
            code = W.DWORD()
            kernel.GetExitCodeProcess(self.p.process, C.byref(code))
            self.exit_code = None if code.value == 259 else code.value
            kernel.TerminateJobObject(self.job, 1)
            for h in (self.p.thread, self.p.process):
                kernel.CloseHandle(h)
        kernel.CloseHandle(self.job)

    def held(self) -> int:
        """The memory that it and its children hold now, in bytes."""
        total = 0
        for pid in self.pids():
            h, m = kernel.OpenProcess(0x1000, False, pid), Memory(cb=C.sizeof(Memory))
            if h:
                kernel.K32GetProcessMemoryInfo(h, C.byref(m), C.sizeof(m))
                kernel.CloseHandle(h)
                total += m.now
        return total

    def pids(self) -> set[int]:
        """The program and whatever it has started."""
        got = (C.c_size_t * 1025)()
        kernel.QueryInformationJobObject(self.job, 3, got, C.sizeof(got), None)
        return set(got[1:1 + min(1024, got[0] >> 32)])

    def running(self) -> bool:
        return kernel.WaitForSingleObject(self.p.process, 0) == 258

    def windows(self) -> list[Window]:
        """Those that would be seen, the front one first."""
        got = []

        def one(hwnd, _):
            if user.IsWindowVisible(W.HWND(hwnd)):
                w = Window(hwnd)
                if w.w > 1 and w.h > 1 and w.pid in mine and not w.cls.startswith("UAC"):
                    got.append(w)
            return True
        mine = self.pids()
        user.EnumDesktopWindows(self.desk, SEE(one), 0)
        return got

    def window(self, title: str = "") -> Window | None:
        got = [w for w in self.windows() if title.lower() in w.title.lower()]
        return max(got, key=lambda w: (bool(w.title), w.w * w.h)) if got else None

    def wait(self, seconds: float = 20, title: str = "", still: float = 0.4) -> Window | None:
        """Until a window is there and has stopped changing. None if there is none in time."""
        end, last, since = time.perf_counter() + seconds, None, 0.0
        while time.perf_counter() < end:
            w = self.window(title)
            if w is None and not self.running():
                return None
            if w is not None:
                if not hasattr(self, "first"):
                    self.first = time.perf_counter() - self.began
                now = zlib.crc32(w.pixels())
                if now != last:
                    last, since = now, time.perf_counter()
                elif time.perf_counter() - since >= still:
                    return w
            time.sleep(0.05)
        return self.window(title)


def person() -> dict:
    """What the person at the computer has: the window in front of them, the place of their mouse, and how often their clipboard has changed."""
    p = W.POINT()
    user.GetCursorPos(C.byref(p))
    return {"front": user.GetForegroundWindow() or 0, "mouse": (p.x, p.y), "clipboard": user.GetClipboardSequenceNumber()}


def run(command: list[str], shot: str = "", steps: list[dict] = (), seconds: float = 20, title: str = "", cwd: str | None = None, env: dict | None = None, still: float = 0.4) -> dict:
    """The whole of it in one call: {ok, first_window_s, windows, pictures, memory_mb, exit_code, seen}. seen: how often a window of it was found on the
    person's own desktop. It must be 0."""
    out: dict = {"seen": 0}
    here: list[Unseen] = []

    def work() -> None:                                               # a new thread, for a thread that has a window cannot change its desktop
        try:
            with Unseen(command, cwd, env) as u:
                here.append(u)
                w = u.wait(seconds, title, still)
                pictures = []
                for s in steps if w else ():
                    kind, v = next(iter(s.items()))
                    if kind in ("click", "double", "right"):
                        w.click(*v, button=kind)
                    elif kind == "type":
                        w.write(v)
                    elif kind == "key":
                        w.key(v)
                    elif kind == "wait":
                        time.sleep(v)
                    elif kind == "size":
                        user.SetWindowPos(W.HWND(w.hwnd), None, 0, 0, v[0], v[1], 0x16)
                    elif kind == "window":
                        w = u.wait(5, v) or w
                    elif kind == "shot":
                        w = u.wait(5, w.title) or w
                        w.save(v)
                        pictures.append(v)
                    if kind not in ("wait", "shot", "window"):
                        time.sleep(0.15)
                if w and shot:
                    w = u.wait(5, w.title if steps else title, still) or w
                    w.save(shot)
                    pictures.append(shot)
                out.update(ok=w is not None, first_window_s=round(getattr(u, "first", -1), 2), windows=[{"title": x.title, "class": x.cls, "size": [x.w, x.h]} for x in u.windows()],
                           pictures=pictures, processes=len(u.pids()))
            out.update(memory_mb=round(u.memory / 1e6), exit_code=u.exit_code)
        except Exception as e:                                        # noqa: BLE001  the answer says what went wrong
            out.update(ok=False, error="%s: %s" % (type(e).__name__, e))

    def shown(hwnd, _):                                               # this thread is still on the person's own desktop: nothing of the program may be there
        pid = W.DWORD()
        user.GetWindowThreadProcessId(hwnd, C.byref(pid))
        out["seen"] += bool(user.IsWindowVisible(W.HWND(hwnd)) and pid.value in mine)
        return True
    t = threading.Thread(target=work)
    t.start()
    while t.is_alive():
        mine = here[0].pids() if here else set()
        user.EnumWindows(SEE(shown), 0)
        t.join(0.1)
    if here and hasattr(here[0], "desk"):
        user.CloseDesktop(here[0].desk)
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--shot", default="", metavar="FILE.png")
    a.add_argument("--steps", metavar="FILE.json")
    a.add_argument("--list", action="store_true")
    a.add_argument("--title", default="", help="wait for the window whose title has this in it")
    a.add_argument("--wait", type=float, default=20, metavar="SECONDS", help="how long to wait for it (20)")
    a.add_argument("--still", type=float, default=0.4, metavar="SECONDS", help="how long it must not change before it counts as drawn (0.4); more for one that loads slowly")
    a.add_argument("--cwd")
    a.add_argument("command", nargs=argparse.REMAINDER)
    o = a.parse_args()
    command = o.command[1:] if o.command[:1] == ["--"] else o.command
    if not command or not (o.shot or o.steps or o.list):
        a.print_help()
        return 2
    steps = json.load(open(o.steps, encoding="utf-8")) if o.steps else []
    r = run(command, o.shot, steps, o.wait, o.title, o.cwd, still=o.still)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
